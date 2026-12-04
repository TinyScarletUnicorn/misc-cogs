from dataclasses import dataclass
from typing import Optional


MAX_PAGE_LEN = 4000
MAX_COMPONENTS = 40
ACTION_COLORS = {
    "EDIT": 0xFEE750,
    "DELETE": 0xED4245,
}


@dataclass(frozen=True)
class LogComponent:
    text: str
    accent_color: Optional[int] = None
    is_container: bool = True


def format_log_entry(output_values, accent_color=None):
    metadata_columns = (
        "msg_type",
        "server_id",
        "channel_id",
        "user_id",
        "timestamp",
    )
    first_line = " • ".join(
        output_values[column]
        for column in metadata_columns
        if column in output_values
    )
    extra_lines = [
        "{}: {}".format(column, value)
        for column, value in output_values.items()
        if column not in metadata_columns and column != "clean_content"
    ]
    clean_content = output_values.get("clean_content", "")
    text = "\n".join(
        line for line in (first_line, *extra_lines, clean_content) if line
    )
    return LogComponent(text or " ", accent_color)


def pages_to_text(pages):
    return "\n".join(
        component.text for page in pages for component in page
    )


def paginate_log_entries(entries, header=None):
    pages = []
    page = []
    page_length = 0
    component_count = 0

    def finish_page():
        nonlocal page, page_length, component_count
        if page:
            pages.append(page)
        page = []
        page_length = 0
        component_count = 0

    if header is not None:
        page.append(LogComponent(header, is_container=False))
        page_length = len(header)
        component_count = 1

    for entry in entries:
        remaining_text = entry.text
        while remaining_text:
            if (
                page_length == MAX_PAGE_LEN
                or component_count + 2 > MAX_COMPONENTS
            ):
                finish_page()

            available_length = MAX_PAGE_LEN - page_length
            chunk = remaining_text[:available_length]
            page.append(LogComponent(chunk, entry.accent_color))
            page_length += len(chunk)
            component_count += 2
            remaining_text = remaining_text[len(chunk):]

            if remaining_text:
                finish_page()

    finish_page()
    return pages
