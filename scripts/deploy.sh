#!/usr/bin/env bash
# Usage: scripts/deploy.sh <project> <environment> <image_tag>
#
# 1. Registers new revisions of the migrate/api/worker/web task definitions,
#    identical to the latest revision (owned by Terraform) except for the image tag.
# 2. Runs database migrations as a one-off task and stops if they fail.
# 3. Updates the services. api and web use ECS canary deployments: a slice of
#    traffic goes to the new version first and ECS rolls back automatically if the
#    deployment alarms fire (see infra/terraform/app/ecs.tf).
# Rolling back = running this script with the previous tag (deploy.yml, manual run).
set -euo pipefail

project=$1 env=$2 tag=$3
cluster="$project-$env"
registry="$(aws sts get-caller-identity --query Account --output text).dkr.ecr.${AWS_REGION:?}.amazonaws.com"

register() { # <family> <repository> -> prints new task definition ARN
  aws ecs describe-task-definition --task-definition "$1" --query taskDefinition --output json |
    jq --arg image "$registry/$2:$tag" '
      .containerDefinitions[0].image = $image
      | del(.taskDefinitionArn, .revision, .status, .requiresAttributes, .compatibilities,
            .registeredAt, .registeredBy, .deregisteredAt)' >/tmp/taskdef.json
  aws ecs register-task-definition --cli-input-json file:///tmp/taskdef.json \
    --query taskDefinition.taskDefinitionArn --output text
}

echo "::group::Register task definitions for $tag"
migrate_td=$(register "$cluster-migrate" "$project-api")
api_td=$(register "$cluster-api" "$project-api")
worker_td=$(register "$cluster-worker" "$project-api")
web_td=$(register "$cluster-web" "$project-web")
echo "::endgroup::"

echo "::group::Run migrations"
network=$(aws ecs describe-services --cluster "$cluster" --services api \
  --query 'services[0].networkConfiguration' --output json)
task=$(aws ecs run-task --cluster "$cluster" --task-definition "$migrate_td" \
  --launch-type FARGATE --network-configuration "$network" \
  --query 'tasks[0].taskArn' --output text)
aws ecs wait tasks-stopped --cluster "$cluster" --tasks "$task"
exit_code=$(aws ecs describe-tasks --cluster "$cluster" --tasks "$task" \
  --query 'tasks[0].containers[0].exitCode' --output text)
if [[ "$exit_code" != "0" ]]; then
  echo "::error::Migration task exited with $exit_code; nothing was rolled out. Check /ecs/$cluster logs."
  exit 1
fi
echo "::endgroup::"

echo "::group::Roll out services"
aws ecs update-service --cluster "$cluster" --service worker --task-definition "$worker_td" >/dev/null
aws ecs update-service --cluster "$cluster" --service api --task-definition "$api_td" >/dev/null
aws ecs update-service --cluster "$cluster" --service web --task-definition "$web_td" >/dev/null
# A canary takes 10+ minutes (5 at 10% traffic, then a 5-minute bake) and one waiter
# call gives up after 10, so allow three.
for attempt in 1 2 3; do
  aws ecs wait services-stable --cluster "$cluster" --services api web worker && break
  if [[ $attempt == 3 ]]; then
    echo "::error::Services did not settle within 30 minutes. Check the ECS deployment events."
    exit 1
  fi
done
echo "::endgroup::"

# services-stable also returns after an automatic rollback, so confirm what is live.
for service in api web worker; do
  live=$(aws ecs describe-services --cluster "$cluster" --services "$service" \
    --query 'services[0].taskDefinition' --output text)
  expected_var="${service}_td"
  if [[ "$live" != "${!expected_var}" ]]; then
    echo "::error::$service was rolled back to $live (deployment alarm or failed health checks)."
    exit 1
  fi
done
echo "Deployed $tag to $env."
