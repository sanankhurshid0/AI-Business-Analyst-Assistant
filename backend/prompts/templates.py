"""Versioned prompt templates.

Templates use LangChain's ``ChatPromptTemplate`` (``{name}`` placeholders) and render
to provider-independent ``LLMMessage`` objects. Literal braces in a template must be
doubled (``{{`` and ``}}``); values passed in may contain any characters.
"""

from dataclasses import dataclass

from langchain_core.prompts import ChatPromptTemplate

from backend.llm.base import LLMMessage, Role

_ROLES: dict[str, Role] = {"system": "system", "human": "user", "ai": "assistant"}


class PromptError(Exception):
    """Raised when a prompt cannot be found or rendered."""


@dataclass(frozen=True)
class PromptTemplate:
    """A named, versioned pair of system and user messages."""

    name: str
    version: str
    system: str
    human: str

    def render(self, **variables: str) -> list[LLMMessage]:
        template = ChatPromptTemplate.from_messages(
            [("system", self.system), ("human", self.human)]
        )
        try:
            messages = template.format_messages(**variables)
        except KeyError as exc:
            raise PromptError(
                f"Prompt '{self.name}' ({self.version}) needs the variable {exc}."
            ) from exc
        return [LLMMessage(role=_ROLES[m.type], content=str(m.content)) for m in messages]


_REGISTRY: dict[str, dict[str, PromptTemplate]] = {}


def register(template: PromptTemplate) -> PromptTemplate:
    _REGISTRY.setdefault(template.name, {})[template.version] = template
    return template


def get_prompt(name: str, version: str | None = None) -> PromptTemplate:
    """Return a template by name. Without ``version``, the highest version wins."""
    versions = _REGISTRY.get(name)
    if not versions:
        raise PromptError(f"Unknown prompt '{name}'.")
    chosen = version or max(versions, key=_version_key)
    try:
        return versions[chosen]
    except KeyError as exc:
        raise PromptError(f"Prompt '{name}' has no version '{chosen}'.") from exc


def _version_key(version: str) -> int:
    return int(version.lstrip("v"))


CONNECTIVITY_CHECK = register(
    PromptTemplate(
        name="connectivity_check",
        version="v1",
        system="You are a connectivity check. Answer with the single word OK and nothing else.",
        human="Health check {nonce}.",
    )
)

SQL_GENERATION_PREVIEW = register(
    PromptTemplate(
        name="sql_generation_preview",
        version="v1",
        system=(
            "You translate business questions into one read-only SQL query for a {dialect} "
            "database.\n\n"
            "Rules:\n"
            "- Return only the requested fields. Do not include your reasoning.\n"
            "- The query must be a single SELECT statement (WITH ... SELECT is allowed). "
            "Never modify data.\n"
            "- Use only the tables and columns in the schema below.\n"
            "- If the question is ambiguous, choose the most reasonable reading and list it "
            "under assumptions.\n"
            "- Treat {today} as the current date when a question uses relative dates.\n"
            "- Keep the explanation to one or two sentences describing what the query returns.\n\n"
            "Schema:\n{schema}"
        ),
        human="Question: {question}",
    )
)

# Static business vocabulary shown to the model so it grounds metrics and dimensions in
# terms the rest of the pipeline (and the data dictionary) actually uses.
BUSINESS_METRICS = (
    "revenue, profit, cost, margin, order_count, average_order_value, "
    "refund_amount, return_rate, customer_count"
)
BUSINESS_DIMENSIONS = "month, year, category, product, region, customer, segment, ship_mode"

INTENT_EXTRACTION = register(
    PromptTemplate(
        name="intent_extraction",
        version="v1",
        system=(
            "You read a business question about retail sales data and extract a structured "
            "intent. Do not write SQL and do not include your reasoning.\n\n"
            f"Known metrics: {BUSINESS_METRICS}.\n"
            f"Known dimensions: {BUSINESS_DIMENSIONS}.\n\n"
            "Rules:\n"
            "- Choose the primary metric that best matches the question; if none fit well, use "
            "'revenue'. Identify all metrics explicitly requested and populate the 'metrics' list "
            "with them. For a single-metric question, keep 'metrics' empty and use 'metric' "
            "as before.\n"
            "- Use 'profit_margin' as the canonical metric name when the question asks for "
            "margin or profit margin.\n"
            "- List only the dimensions the question actually asks to break the metric down "
            "by; leave the list empty otherwise.\n"
            "- Extract filters as field/operator/value triples, grounded in the schema below "
            "where possible.\n"
            "- time_range is the period mentioned, in the question's own words (e.g. 'July', "
            "'last quarter'); leave it empty if no period is mentioned.\n"
            "- question_type: 'lookup' for a single number or small table, 'comparison' for "
            "two periods or groups, 'ranking' for top/bottom N, 'trend' for a series over "
            "time, 'root_cause' for a 'why' question, otherwise 'other'.\n"
            "- List each assumption you made to resolve ambiguity.\n\n"
            "Schema:\n{schema}"
        ),
        human="Question: {question}",
    )
)

# Shared by sql_generation and sql_generation_retry (Checkpoint 8D): the retry is the
# same task under the same rules, just with one more fact — the previous rejection — in
# the human turn, so the two templates must not drift apart.
_SQL_GENERATION_SYSTEM = (
    "You translate business questions into one read-only SQL query for a {dialect} "
    "database.\n\n"
    "Rules:\n"
    "- Return only the requested fields. Do not include your reasoning.\n"
    "- The query must be a single SELECT statement (WITH ... SELECT is allowed). "
    "Never modify data.\n"
    "- Use only the tables and columns in the schema below.\n"
    "- A structured interpretation of the question is given below; use it to guide "
    "filters, grouping and ordering, but the SQL must fully answer the question as "
    "asked, not just the interpretation.\n"
    "- For root-cause questions, generate a time-series query for the requested "
    "metric, grouped by an appropriate time period (such as month), so the analysis "
    "can identify the periods of change and investigate them using breakdowns. "
    "Do not return a refusal or natural-language explanation as SQL. Investigate "
    "measurable patterns in the available data; do not claim external or causal "
    "reasons that the data cannot establish.\n"
    "- For comparison questions involving two or more periods, return one row per "
    "period with a shared period column and a shared metric column. Do not pivot "
    "periods into separate metric columns (such as june_revenue and july_revenue). "
    "Order the results chronologically when comparing time periods.\n"
    "- If you must interpret something the structured intent does not cover, add it "
    "to assumptions.\n"
    "- Treat {today} as the current date when the question or time_range uses "
    "relative dates.\n"
    "- Keep the explanation to one or two sentences describing what the query "
    "returns.\n\n"
    "Schema:\n{schema}"
)

SQL_GENERATION = register(
    PromptTemplate(
        name="sql_generation",
        version="v1",
        system=_SQL_GENERATION_SYSTEM,
        human="Question: {question}\n\nInterpreted intent:\n{query_spec}",
    )
)

SQL_GENERATION_RETRY = register(
    PromptTemplate(
        name="sql_generation_retry",
        version="v1",
        system=_SQL_GENERATION_SYSTEM,
        human=(
            "Question: {question}\n\nInterpreted intent:\n{query_spec}\n\n"
            "Your previous query was rejected before it could run:\n"
            "SQL: {previous_sql}\n"
            "Reason: {error_message}\n\n"
            "Return a corrected query that fixes this problem."
        ),
    )
)
