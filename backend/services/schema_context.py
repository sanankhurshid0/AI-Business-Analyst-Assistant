"""Render a discovered schema as compact text for an LLM prompt.

Plain, deterministic text: table and column names, types, keys, allowed values
(from CHECK constraints) and business definitions (from column comments).
"""

from backend.schemas.schema_info import DatabaseSchema, TableInfo


def format_schema_for_prompt(schema: DatabaseSchema) -> str:
    """Return the schema as text, one table per block, followed by the join paths."""
    lines = [f"DATABASE DIALECT: {schema.dialect}", ""]
    for table in schema.tables:
        lines.extend(_format_table(table))
        lines.append("")

    lines.append("RELATIONSHIPS")
    for relationship in schema.relationships:
        source = ", ".join(relationship.from_columns)
        target = ", ".join(relationship.to_columns)
        lines.append(f"  {relationship.from_table}.{source} -> {relationship.to_table}.{target}")
    return "\n".join(lines)


def _format_table(table: TableInfo) -> list[str]:
    header = f"TABLE {table.name}"
    if table.description:
        header += f" -- {table.description}"
    lines = [header]

    references = {
        fk.columns[0]: f"REFERENCES {fk.referred_table}({fk.referred_columns[0]})"
        for fk in table.foreign_keys
        if len(fk.columns) == 1
    }
    single_unique = {columns[0] for columns in table.unique_constraints if len(columns) == 1}

    for column in table.columns:
        parts = [f"  {column.name} {column.type}"]
        if column.primary_key:
            parts.append("PRIMARY KEY")
        elif not column.nullable:
            parts.append("NOT NULL")
        if column.name in single_unique:
            parts.append("UNIQUE")
        if column.name in references:
            parts.append(references[column.name])
        if column.description:
            parts.append(f"-- {column.description}")
        lines.append(" ".join(parts))

    for columns in table.unique_constraints:
        if len(columns) > 1:
            lines.append(f"  UNIQUE ({', '.join(columns)})")
    for check in table.check_constraints:
        lines.append(f"  CHECK {check.expression}")
    return lines
