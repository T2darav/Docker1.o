"""The one place that talks to the model. Swap prompts/models here, not in callers."""

from dataclasses import dataclass

from anthropic import AsyncAnthropic

from app.agents.schemas import Product, StoreBuildout
from app.config import Settings

SYSTEM_PROMPT = """You plan e-commerce store launches for small businesses.
From the owner's brief, produce a concrete build-out they can act on this week:
a store name and tagline, who the store is for, 5-8 launch products with short
descriptions and realistic USD prices, the sections the storefront needs, and an
ordered launch checklist. Use only what the brief supports; where you assume
something, say so in the relevant description."""


class AgentRefused(Exception):
    def __init__(self, category: str | None) -> None:
        super().__init__(category or "unspecified")
        self.category = category


@dataclass(frozen=True)
class BuildoutResult:
    output: StoreBuildout
    model: str
    input_tokens: int
    output_tokens: int


async def generate_store_buildout(
    client: AsyncAnthropic | None, settings: Settings, brief: str
) -> BuildoutResult:
    if client is None:  # AGENT_BACKEND=stub
        return _stub(brief)
    response = await client.beta.messages.parse(
        model=settings.agent_model,
        max_tokens=16000,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": brief}],
        thinking={"type": "adaptive"},
        output_config={"effort": settings.agent_effort},
        output_format=StoreBuildout,
        # If the primary model declines on policy grounds, the API retries on a
        # suitable fallback model inside the same call.
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
    )
    if response.stop_reason == "refusal":
        raise AgentRefused(response.stop_details.category if response.stop_details else None)
    if response.parsed_output is None:
        raise RuntimeError(f"no structured output (stop_reason={response.stop_reason})")
    return BuildoutResult(
        output=response.parsed_output,
        model=response.model,
        input_tokens=response.usage.input_tokens,
        output_tokens=response.usage.output_tokens,
    )


def _stub(brief: str) -> BuildoutResult:
    name = brief.split(".")[0][:40].strip() or "Your store"
    return BuildoutResult(
        output=StoreBuildout(
            store_name=f"{name} Co.",
            tagline="Stub output: set AGENT_BACKEND=anthropic for real plans.",
            target_customer="Placeholder customer",
            products=[Product(name="Sample product", description="Placeholder", price_usd=25.0)],
            storefront_sections=["Home", "Shop", "About", "Contact"],
            launch_checklist=["Connect a payment provider", "Add products", "Announce launch"],
        ),
        model="stub",
        input_tokens=0,
        output_tokens=0,
    )
