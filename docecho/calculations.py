"""Deterministic aggregates over imported rows. Only values enter DuckDB."""
import csv
import json
import re
from decimal import Decimal, localcontext
from io import StringIO

from openpyxl.utils import get_column_letter

COMMAND = re.compile(
    r"^(?:please\s+)?(?:(?:what(?:'s| is)|show(?: me)?|calculate|give me|find)\s+)?(?:the\s+)?"
    r"(sum|total|average|avg|minimum|min|maximum|max|count)\s+(?:of\s+)?"
    r"(.+?)(?:\s+by\s+(.+?))?(?:\s+in\s+(.+?))?[?.]?$", re.I)
RANK = re.compile(
    r"^(?:which|what) (.+?) has (?:the )?(highest|lowest) (total|average|count|sum) "
    r"(?:of )?(.+?)(?:\s+in\s+(.+?))?[?.]?$", re.I)
NUMBER = re.compile(r"[+-]?(?:\d{1,24}|\d{1,3}(?:,\d{3}){1,7})(?:\.\d{1,8})?", re.ASCII)
HELP = "Use a column header, for example “Total Revenue by Team in Sales”."


def tables(lib, chat):
    with lib.db() as db:
        sheets = db.execute("""SELECT d.id,d.name,s.name,s.sheet_rows FROM docs d JOIN sheets s
                               ON s.doc=d.id WHERE d.chat=?""", (chat,))
        for doc, name, sheet, rows in sheets:
            yield doc, name, sheet, json.loads(rows)
        files = db.execute("SELECT id,name,pages FROM docs WHERE chat=? AND lower(name) LIKE '%.csv'", (chat,))
        for doc, name, pages in files:
            reader = csv.reader(StringIO(json.loads(pages)[0][2]), strict=True)
            try:
                rows = [(i, row) for i, row in enumerate(reader, 1) if any(row)]
            except csv.Error as exc:
                raise ValueError("Check the CSV quoting and column separators.") from exc
            if rows:
                yield doc, name, "CSV", rows


def aggregate(values, groups, operation):
    import duckdb
    # Static SQL, no input filenames, identifiers, column expressions or generated SQL.
    with duckdb.connect(config={"enable_external_access":"false", "threads":"1",
                                "memory_limit":"128MB"}) as conn:
        rows = conn.execute("""
            WITH t AS (SELECT unnest(?) AS label, unnest(?)::DECIMAL(32,8) AS amount)
            SELECT label, count(*), sum(amount), min(amount), max(amount)
            FROM t GROUP BY label ORDER BY label LIMIT 101
        """, [groups, values]).fetchall()
    if len(rows) > 100:
        raise ValueError("More than 100 groups. Choose a smaller grouping column.")
    for label, count, total, low, high in rows:
        if operation == "count":
            value = Decimal(count)
        else:
            result = {"min": low, "minimum": low, "max": high, "maximum": high}.get(operation, total)
            if operation in ("average","avg"):
                with localcontext() as ctx:
                    ctx.prec = 42
                    result = total / count
            value = result
        yield label, value


def calculate(lib, chat, question):
    if not any(d["name"].lower().endswith((".csv",".xlsx")) for d in chat["docs"]):
        return None
    rank = RANK.fullmatch(question.strip())
    match = rank or COMMAND.fullmatch(question.strip())
    if not match:
        return None
    fields = [s.strip().casefold() if s else "" for s in match.groups()]
    if rank:
        group, direction, op, column, target = fields
    else:
        op, column, group, target = fields
    selected = None
    for doc, name, sheet, rows in tables(lib, chat["id"]):
        if target and target not in {name.casefold(),sheet.casefold(),f"{name}/{sheet}".casefold()}:
            continue
        headers = [s.strip().casefold() for s in rows[0][1]]
        if column not in headers or (group and group not in headers):
            continue
        if headers.count(column) > 1 or (group and headers.count(group) > 1):
            raise ValueError("Duplicate headers. Give each column a unique name.")
        if selected:
            raise ValueError("Several sheets match. Specify the file and sheet, e.g. “Total Revenue in sales.xlsx/May”.")
        selected = doc, name, sheet, rows, headers
    if not selected:
        raise ValueError("No matching table. " + HELP + " Older XLSX files need importing in a new chat.")
    doc, name, sheet, rows, headers = selected
    col = headers.index(column)
    key = headers.index(group) if group else None
    values, groups, included = [], [], []
    for number, row in rows[1:]:
        if len(row) != len(headers):
            raise ValueError(f"Row {number} has a different number of fields. Check the table.")
        raw = row[col].strip()
        if not raw:
            continue
        if op != "count" and not NUMBER.fullmatch(raw):
            raise ValueError(f"Check the number in {get_column_letter(col+1)}{number}. Use plain decimal values.")
        values.append("1" if op == "count" else raw.replace(",", ""))
        groups.append(row[key].strip() if group else "")
        included.append(number)
    if not values:
        raise ValueError("No nonempty values in that column.")
    result = list(aggregate(values, groups, op))
    if rank:
        best = (max if direction == "highest" else min)(v for _,v in result)
        result = [(k,v) for k,v in result if v == best]
    def display(value):
        return format(value, ".8f").rstrip("0").rstrip(".")
    # Put untrusted labels in inline code, never in Markdown headings or citations.
    def literal(s):
        return "`" + " ".join(s.replace("`","'").split()).replace("[","［").replace("]","］") + "`"
    label = rows[0][1][col]
    heading = op.title() + " of " + literal(label)
    if group:
        heading += " by " + literal(rows[0][1][key])
        if rank:
            heading = direction.title() + " " + heading
        lines = [f"- {literal(k or '(blank)')} — **{display(v)}** [1]" for k,v in result]
        answer = heading + "\n\n" + "\n".join(lines)
    else:
        answer = f"{heading} — **{display(result[0][1])}** [1]"
    letter = get_column_letter(col+1)
    detail = (f"{sheet} · {letter}{included[0]}:{letter}{included[-1]} · {len(values)} nonempty values\n"
              f"{op.title()} of {label}" + (f" grouped by {rows[0][1][key]}" if group else ""))
    if op in ("average","avg"):
        detail += "\nAverages rounded to eight decimal places."
    if sheet != "CSV":
        detail += "\nUses saved workbook values. Blank or uncached cells are skipped."
    source = dict(doc=doc, name=name, method="Calculation", page=sheet, body=detail)
    return answer, source
