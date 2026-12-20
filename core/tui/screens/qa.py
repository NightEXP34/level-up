"""Q&A tutor screen: Socratic chat over learner state and active campaign context."""

from __future__ import annotations

from textual import on, work
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, VerticalScroll
from textual.screen import Screen
from textual.widgets import Button, Footer, Header, Input, Static

from core.config import is_llm_configured
from core.llm_client import LLMClientError, OpenAICompatClient

SYSTEM_PROMPT = (
    "You are a Socratic tutor for a personal learning system. Teach via analogies "
    "and guiding questions. Never spoil active task solutions: if the learner asks "
    "for a direct answer to the current exercise, guide them with questions instead. "
    "Keep replies concise."
)


class QAScreen(Screen):
    BINDINGS = [Binding("escape", "app.pop_screen", "Back")]

    def __init__(self, stage_id: str | None = None) -> None:
        super().__init__()
        self.stage_id = stage_id
        self.history: list[dict[str, str]] = []

    def compose(self) -> ComposeResult:
        yield Header(show_clock=False)
        yield VerticalScroll(id="qa-transcript")
        with Horizontal(id="qa-input-row"):
            yield Input(placeholder="Ask a question...", id="qa-input")
            yield Button("Send", id="btn-qa-send")
        yield Footer()

    def on_mount(self) -> None:
        transcript = self.query_one("#qa-transcript", VerticalScroll)
        if not is_llm_configured(self.app.config):
            transcript.mount(
                Static(
                    "[bold]Self-audit is offline.[/bold] No LLM endpoint is configured.\n"
                    "Run `level-up config --base-url ...` (optionally with "
                    "`--api-key` and `--model`) to enable the Q&A tutor.",
                    id="qa-offline-notice",
                    classes="status-hint",
                )
            )
            self.query_one("#btn-qa-send", Button).disabled = True
            return

        context = self._build_context()
        transcript.mount(
            Static(
                "[bold]Q&A Tutor[/bold] [dim]Socratic mode: analogies and "
                "guiding questions, no solution spoilers.[/dim]",
                id="qa-context-header",
            )
        )
        if context:
            transcript.mount(Static(context, id="qa-context", classes="panel"))

    def _build_context(self) -> str:
        parts: list[str] = []
        learner_state = self.app.paths.learner_state_path
        if learner_state.is_file():
            try:
                text = learner_state.read_text(encoding="utf-8")
            except OSError:
                text = ""
            if text.strip():
                excerpt = text.strip()
                if len(excerpt) > 2000:
                    excerpt = excerpt[:2000] + "..."
                parts.append(f"Learner state ({learner_state.name}):\n{excerpt}")

        campaign = self.app.get_active_campaign()
        if campaign is not None:
            parts.append(
                f"Active campaign: {campaign.spec.title} ({campaign.spec.domain})"
            )
            if self.stage_id is not None:
                stage = campaign.stages.get(self.stage_id)
                if stage is not None:
                    parts.append(
                        f"Active stage: {stage.spec.title} "
                        f"(concepts: {', '.join(stage.spec.concepts) or 'n/a'})"
                    )
        return "\n\n".join(parts)

    @on(Button.Pressed, "#btn-qa-send")
    def send_clicked(self) -> None:
        self._send_current_input()

    @on(Input.Submitted, "#qa-input")
    def send_submitted(self) -> None:
        self._send_current_input()

    def _send_current_input(self) -> None:
        if not is_llm_configured(self.app.config):
            self.app.notify("LLM not configured. Run `level-up config --base-url ...`.", severity="warning")
            return
        input_widget = self.query_one("#qa-input", Input)
        question = input_widget.value.strip()
        if not question:
            return
        input_widget.value = ""
        self._append_message("You", question)
        self.history.append({"role": "user", "content": question})
        self._request_reply()

    def _append_message(self, speaker: str, text: str) -> None:
        transcript = self.query_one("#qa-transcript", VerticalScroll)
        transcript.mount(Static(f"[bold]{speaker}:[/bold] {text}"))
        transcript.scroll_end(animate=False)

    @work(thread=True)
    def _request_reply(self) -> None:
        messages = [{"role": "system", "content": SYSTEM_PROMPT}]
        context = self._build_context()
        if context:
            messages.append({"role": "system", "content": f"Context:\n{context}"})
        messages.extend(self.history)
        try:
            client = OpenAICompatClient(self.app.config.llm)
            try:
                response = client.chat(messages)
            finally:
                client.close()
        except LLMClientError as exc:
            self.call_from_thread(self._append_message, "Tutor", f"[bold red]Request failed: {exc}[/bold red]")
            return
        except Exception as exc:
            self.call_from_thread(self._append_message, "Tutor", f"[bold red]Unexpected error: {exc}[/bold red]")
            return
        self.history.append({"role": "assistant", "content": response.content})
        self.call_from_thread(self._append_message, "Tutor", response.content)