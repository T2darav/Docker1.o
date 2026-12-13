import type { AgentRun, StoreBuildout } from "@/lib/api";
import { formatUsd } from "@/lib/pricing";

const STATUS_TEXT: Record<AgentRun["status"], string> = {
  queued: "Queued",
  running: "Working…",
  succeeded: "Ready",
  failed: "Failed",
};

function Plan({ plan }: { plan: StoreBuildout }) {
  return (
    <details>
      <summary>View plan</summary>
      <p>
        <strong>{plan.tagline}</strong>
        <br />
        For: {plan.target_customer}
      </p>
      <table>
        <caption className="muted">Launch products</caption>
        <thead>
          <tr>
            <th scope="col">Product</th>
            <th scope="col">Description</th>
            <th scope="col">Price</th>
          </tr>
        </thead>
        <tbody>
          {plan.products.map((p) => (
            <tr key={p.name}>
              <td>{p.name}</td>
              <td>{p.description}</td>
              <td>{formatUsd(Math.round(p.price_usd * 100))}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <h4>Storefront sections</h4>
      <p>{plan.storefront_sections.join(" · ")}</p>
      <h4>Launch checklist</h4>
      <ol>
        {plan.launch_checklist.map((step) => (
          <li key={step}>{step}</li>
        ))}
      </ol>
    </details>
  );
}

export function RunList({ runs }: { runs: AgentRun[] }) {
  if (!runs.length) return <p className="muted">No build-outs yet. Describe a store above to start one.</p>;
  return (
    <ul className="runs">
      {runs.map((run) => (
        <li key={run.id} className="run">
          <div className="row">
            <h3 style={{ margin: 0 }}>{run.output?.store_name ?? run.brief.slice(0, 60)}</h3>
            <span className={`badge ${run.status}`}>{STATUS_TEXT[run.status]}</span>
          </div>
          {run.error && <p className="error">{run.error}</p>}
          {run.output && <Plan plan={run.output} />}
        </li>
      ))}
    </ul>
  );
}
