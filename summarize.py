#!/usr/bin/env python3
"""Summarize attendance information exported from Zoom CSV reports."""

from __future__ import annotations

import argparse
import csv
import datetime as dt
from pathlib import Path
from typing import Dict, List, Tuple


DATE_PATTERNS = (
    "%m/%d/%y %H:%M",
    "%m/%d/%Y %H:%M",
    "%m/%d/%y %H:%M:%S",
    "%m/%d/%Y %H:%M:%S",
    "%Y-%m-%d %H:%M",
    "%Y-%m-%d %H:%M:%S",
)


AttendanceRecord = Tuple[str, str]
AttendanceSummary = Dict[str, Dict[str, AttendanceRecord]]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Summarize attendee counts and the days they joined."
    )
    parser.add_argument("csv_path", type=Path, help="Path to the Zoom export CSV.")
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        help="Where to write the summary CSV (defaults to <input>_summary.csv).",
    )
    parser.add_argument(
        "--include-host",
        action="store_true",
        help="Include host records (skipped by default).",
    )
    parser.add_argument(
        "--name-field",
        default="Name (original name)",
        help="CSV column name that holds attendee names.",
    )
    parser.add_argument(
        "--topic-field",
        default="Topic",
        help="CSV column name that holds the meeting topic/title.",
    )
    parser.add_argument(
        "--date-field",
        default="Start time",
        help="CSV column name that holds the meeting start date.",
    )
    return parser.parse_args()


def normalize_date(raw_value: str) -> str | None:
    value = raw_value.strip()
    if not value:
        return None

    for pattern in DATE_PATTERNS:
        try:
            parsed = dt.datetime.strptime(value, pattern)
            return parsed.date().isoformat()
        except ValueError:
            continue

    # Fall back to just the first token (e.g. "11/30/25").
    head = value.split()[0]
    for pattern in ("%m/%d/%y", "%m/%d/%Y", "%Y-%m-%d"):
        try:
            parsed = dt.datetime.strptime(head, pattern)
            return parsed.date().isoformat()
        except ValueError:
            continue

    return head or None


def summarize_attendance(
    csv_path: Path,
    name_field: str,
    topic_field: str,
    date_field: str,
    include_host: bool,
) -> AttendanceSummary:
    summary: AttendanceSummary = {}

    with csv_path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise ValueError("The CSV file does not contain a header row.")
        if name_field not in reader.fieldnames:
            raise ValueError(f"Could not find column '{name_field}' in the CSV.")
        if topic_field not in reader.fieldnames:
            raise ValueError(f"Could not find column '{topic_field}' in the CSV.")
        if date_field not in reader.fieldnames:
            raise ValueError(f"Could not find column '{date_field}' in the CSV.")

        for row in reader:
            raw_name = (row.get(name_field) or "").strip()
            if not raw_name:
                continue

            if not include_host:
                host_email = (row.get("Host email") or "").strip().lower()
                attendee_email = (row.get("Email") or "").strip().lower()
                if host_email and attendee_email and attendee_email == host_email:
                    continue

            raw_date = row.get(date_field) or ""
            normalized_date = normalize_date(raw_date)
            if not normalized_date:
                continue
            meeting_name = (row.get(topic_field) or "").strip() or "Unknown meeting"
            raw_meeting_id = ""
            for key in ("Meeting ID", "Meeting Id", "Meeting id", "MeetingID", "ID"):
                raw_meeting_id = (row.get(key) or "").strip()
                if raw_meeting_id:
                    break
            raw_start_value = raw_date.strip()
            session_key_parts = [raw_meeting_id, raw_start_value, meeting_name.lower()]
            session_key = "|".join(part for part in session_key_parts if part)
            if not session_key:
                session_key = normalized_date

            attendee_sessions = summary.setdefault(raw_name, {})
            attendee_sessions.setdefault(session_key, (normalized_date, meeting_name))

    return summary


def format_table(rows: List[Dict[str, str]]) -> str:
    if not rows:
        return "No attendees found."

    name_width = max(len("Name"), max(len(row["Name"]) for row in rows))
    count_width = max(len("Sessions"), max(len(row["Sessions"]) for row in rows))

    header = f"{'Name'.ljust(name_width)}  {'Sessions'.rjust(count_width)}  Days"
    separator = "-" * len(header)
    lines = [header, separator]

    for row in rows:
        lines.append(
            f"{row['Name'].ljust(name_width)}  "
            f"{row['Sessions'].rjust(count_width)}  "
            f"{row['Days']}"
        )

    return "\n".join(lines)


def main() -> None:
    args = parse_args()
    csv_path = args.csv_path.expanduser().resolve()
    if not csv_path.exists():
        raise SystemExit(f"CSV file '{csv_path}' not found.")

    summary = summarize_attendance(
        csv_path=csv_path,
        name_field=args.name_field,
        topic_field=args.topic_field,
        date_field=args.date_field,
        include_host=args.include_host,
    )

    table_rows = []
    for name, sessions in summary.items():
        sorted_sessions = sorted(
            sessions.values(), key=lambda entry: (entry[0], entry[1].lower())
        )
        session_descriptions = ", ".join(
            f"{date} - {meeting}" if meeting else date
            for date, meeting in sorted_sessions
        )
        table_rows.append(
            {
                "Name": name,
                "Sessions": str(len(sessions)),
                "Days": session_descriptions,
            }
        )

    table_rows.sort(key=lambda item: (-int(item["Sessions"]), item["Name"].lower()))

    print(format_table(table_rows))

    output_path = args.output
    if output_path is None:
        output_path = csv_path.with_name(f"{csv_path.stem}_summary.csv")
    else:
        output_path = output_path.expanduser()

    with output_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["Name", "Sessions", "Days"])
        for row in table_rows:
            writer.writerow([row["Name"], row["Sessions"], row["Days"]])

    print(f"\nSaved summary to {output_path}")


if __name__ == "__main__":
    main()

