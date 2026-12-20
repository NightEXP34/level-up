"""Stage workspace screen: prompt, editor, evaluation, hints, boss gate."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

from textual import on, work
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.message import Message
from textual.screen import ModalScreen, Screen
from textual.widgets import Button, Footer, Header, Markdown, Static, TextArea

from core.engines.progression import ProgressionEngine
from core.engines.streak import StreakEngine
from core.evaluators import RubricLLMEvaluator, get_evaluator
from core.media.image_viewer import open_external_viewer
from core.schemas.campaign import LoadedCampaign, LoadedStage
from core.tui.screens.concept_card import ConceptCardPanel

HINT_LABELS = {
    1: "Tier 1 (-10% XP)",
    2: "Tier 2 (-30% XP)",
    3: "Tier 3 (-60% XP)",
}


class HintModal(ModalScreen[int | None]):
    """Hint ladder: unlock tiers 1-3, each with an XP penalty."""

    BINDINGS = [Binding("escape", "close", "Close", show=True)]

    def __init__(
        self, campaign_slug: str, stage: LoadedStage, initial_tier: int = 0
    ) -> None:
        super().__init__()
        self.campaign_slug = campaign_slug
        self.stage = stage
        self.unlocked_tier = max(0, min(3, initial_tier))

    def _hint_text(self, tier: int) -> str:
        return getattr(self.stage.spec.hints, f"tier_{tier}", "") or ""

    def compose(self) -> ComposeResult:
        with Vertical(id="hint-modal"):
            yield Static(
                f"[bold]Hints: {self.stage.spec.title}[/bold]\n"
                "[dim]Unlocking a hint reduces the XP awarded for this stage.[/dim]",
                id="hint-header",
            )
            for tier in (1, 2, 3):
                with Horizontal(id=f"hint-row-{tier}"):
                    yield Button(
                        f"Unlock {HINT_LABELS[tier]}",
                        id=f"btn-hint-{tier}",
                        disabled=tier <= self.unlocked_tier,
                    )
                    yield Static(
                        self._hint_text(tier) or "[dim]locked[/dim]",
                        id=f"hint-text-{tier}",
                        markup=True,
                    )
            yield Button("Close", id="btn-hint-close")

    @on(Button.Pressed, "#btn-hint-1")
    def _unlock_1(self) -> None:
        self._unlock(1)

    @on(Button.Pressed, "#btn-hint-2")
    def _unlock_2(self) -> None:
        self._unlock(2)

    @on(Button.Pressed, "#btn-hint-3")
    def _unlock_3(self) -> None:
        self._unlock(3)

    @on(Button.Pressed, "#btn-hint-close")
    def _close(self) -> None:
        self.action_close()

    def _unlock(self, tier: int) -> None:
        if tier <= self.unlocked_tier:
            return
        ProgressionEngine(self.app.db).record_hint_used(
            self.campaign_slug, self.stage.id, tier
        )
        self.unlocked_tier = tier
        text = self._hint_text(tier)
        self.query_one(f"#hint-text-{tier}", Static).update(
            text or "[dim](no hint text authored for this tier)[/dim]"
        )
        for other in (1, 2, 3):
            if other <= self.unlocked_tier:
                self.query_one(f"#btn-hint-{other}", Button).disabled = True

    def action_close(self) -> None:
        self.dismiss(self.unlocked_tier if self.unlocked_tier > 0 else None)


class SelfAuditModal(ModalScreen[bool | None]):
    """Offline self-audit: learner compares their answer against a rubric."""

    BINDINGS = [Binding("escape", "cancel", "Cancel", show=True)]

    def __init__(self, rubric_text: str, note: str = "") -> None:
        super().__init__()
        self.rubric_text = rubric_text
        self.note = note

    def compose(self) -> ComposeResult:
        with Vertical(id="audit-modal"):
            if self.note:
                yield Static(self.note, id="audit-note")
            yield Markdown(self.rubric_text or "*(no rubric text available)*", id="audit-rubric")
            with Horizontal(id="audit-buttons"):
                yield Button(
                    "Pass (All Core Concepts, Zero Red Flags)", id="btn-audit-pass"
                )
                yield Button("Needs More Work", id="btn-audit-fail")

    @on(Button.Pressed, "#btn-audit-pass")
    def _pass(self) -> None:
        self.dismiss(True)

    @on(Button.Pressed, "#btn-audit-fail")
    def _fail(self) -> None:
        self.dismiss(False)

    def action_cancel(self) -> None:
        self.dismiss(None)


class BossGateModal(ModalScreen[str | None]):
    """Conceptual explanation gate before a boss stage counts as complete."""

    BINDINGS = [Binding("escape", "cancel", "Cancel", show=True)]

    def __init__(self, prompt_text: str) -> None:
        super().__init__()
        self.prompt_text = prompt_text

    def compose(self) -> ComposeResult:
        with Vertical(id="boss-modal"):
            yield Static(f"[bold]Boss Gate[/bold]\n{self.prompt_text}", id="boss-prompt")
            yield TextArea(id="boss-answer")
            with Horizontal(id="boss-buttons"):
                yield Button("Submit", id="btn-boss-submit")
                yield Button("Cancel", id="btn-boss-cancel")

    @on(Button.Pressed, "#btn-boss-submit")
    def _submit(self) -> None:
        text = self.query_one("#boss-answer", TextArea).text.strip()
        self.dismiss(text)

    @on(Button.Pressed, "#btn-boss-cancel")
    def _cancel(self) -> None:
        self.dismiss(None)

    def action_cancel(self) -> None:
        self.dismiss(None)


class WorkspaceScreen(Screen):
    """Per-stage workspace: prompt, editor buffer, evaluation, and progression."""

    BINDINGS = [
        Binding("ctrl+r", "run_eval", "Run"),
        Binding("c", "toggle_concept", "Concept"),
        Binding("h", "open_hints", "Hints"),
        Binding("e", "open_editor", "Editor"),
        Binding("v", "view_image", "Image"),
        Binding("escape", "go_back", "Back"),
    ]

    def __init__(self, campaign: LoadedCampaign, stage_id: str) -> None:
        super().__init__()
        self.campaign = campaign
        self.stage_id = stage_id
        self.stage: LoadedStage = campaign.stages[stage_id]
        self.boss_gate_active = False
        self.hints_used = 0
        self.stage_workspace: Path | None = None
        self.primary_file: Path | None = None

    def compose(self) -> ComposeResult:
        spec = self.stage.spec
        yield Header(show_clock=False)
        yield Static(
            f"[bold]{spec.title}[/bold]  "
            f"[dim]evaluator: {spec.evaluator.type}  xp: {spec.xp_reward}[/dim]",
            id="ws-info",
        )
        yield ConceptCardPanel(
            self.stage,
            self.campaign.campaign_dir,
            id="concept-panel",
        )
        yield VerticalScroll(Markdown("", id="ws-prompt"), id="ws-prompt-scroll")
        yield TextArea(id="editor")
        yield Static("", id="feedback", markup=True)
        with Horizontal(id="ws-actions"):
            yield Button("Run (ctrl+r)", id="btn-run")
            yield Button("Concept (c)", id="btn-concept")
            yield Button("Hints (h)", id="btn-hints")
            yield Button("Editor (e)", id="btn-editor")
            yield Button("Image (v)", id="btn-image")
            yield Button("Back (esc)", id="btn-back")
        yield Footer()

    def on_mount(self) -> None:
        self._ensure_stage_workspace()
        self._load_prompt()
        self._load_buffer()
        self.query_one("#concept-panel", ConceptCardPanel).display = False
        self._refresh_hints_used()

    def _refresh_hints_used(self) -> None:
        status = self.app.db.get_stage_status(
            self.campaign.spec.slug, self.stage_id
        )
        self.hints_used = status.hints_used if status else 0

    def _ensure_stage_workspace(self) -> None:
        workspace = (
            self.app.paths.workspace_dir / self.campaign.spec.slug / self.stage_id
        )
        workspace.mkdir(parents=True, exist_ok=True)

        existing = [p for p in workspace.iterdir() if p.name != ".aiexclude"]
        if not existing and self.stage.starter_dir.is_dir():
            for item in self.stage.starter_dir.iterdir():
                target = workspace / item.name
                if item.is_dir():
                    shutil.copytree(item, target, dirs_exist_ok=True)
                else:
                    shutil.copy2(item, target)

        aiexclude = workspace / ".aiexclude"
        if not aiexclude.exists():
            aiexclude.write_text("*\n", encoding="utf-8")

        candidates = sorted(
            p
            for p in workspace.iterdir()
            if p.is_file() and not p.name.startswith(".")
        )
        if candidates:
            self.primary_file = candidates[0]
        else:
            self.primary_file = workspace / "response.md"
            self.primary_file.write_text("", encoding="utf-8")
        self.stage_workspace = workspace

    def _load_prompt(self) -> None:
        text = ""
        if self.stage.prompt_path.is_file():
            text = self.stage.prompt_path.read_text(encoding="utf-8", errors="replace")
        self.query_one("#ws-prompt", Markdown).update(text or "*(no prompt.md)*")

    def _load_buffer(self) -> None:
        editor = self.query_one("#editor", TextArea)
        if self.primary_file and self.primary_file.is_file():
            editor.load_text(
                self.primary_file.read_text(encoding="utf-8", errors="replace")
            )
        else:
            editor.load_text("")

    def _save_buffer(self) -> None:
        if self.primary_file is None:
            return
        text = self.query_one("#editor", TextArea).text
        self.primary_file.write_text(text, encoding="utf-8")

    def _set_feedback(self, text: str) -> None:
        self.query_one("#feedback", Static).update(text)

    @on(Button.Pressed, "#btn-run")
    def _btn_run(self) -> None:
        self.action_run_eval()

    @on(Button.Pressed, "#btn-concept")
    def _btn_concept(self) -> None:
        self.action_toggle_concept()

    @on(Button.Pressed, "#btn-hints")
    def _btn_hints(self) -> None:
        self.action_open_hints()

    @on(Button.Pressed, "#btn-editor")
    def _btn_editor(self) -> None:
        self.action_open_editor()

    @on(Button.Pressed, "#btn-image")
    def _btn_image(self) -> None:
        self.action_view_image()

    @on(Button.Pressed, "#btn-back")
    def _btn_back(self) -> None:
        self.action_go_back()

    def action_toggle_concept(self) -> None:
        panel = self.query_one("#concept-panel", ConceptCardPanel)
        if not panel.display and self.boss_gate_active and self.hints_used < 1:
            self.app.notify(
                "Concept Card is locked. Spend Hint Tier 1 first to unlock it.",
                severity="warning",
            )
            return
        panel.display = not panel.display

    def action_open_hints(self) -> None:
        self._refresh_hints_used()

        def _on_result(tier: int | None) -> None:
            if tier:
                self.hints_used = max(self.hints_used, tier)

        self.app.push_screen(
            HintModal(self.campaign.spec.slug, self.stage, initial_tier=self.hints_used),
            _on_result,
        )

    def action_open_editor(self) -> None:
        self._save_buffer()
        editor_cmd = (
            self.app.config.editor
            or os.environ.get("EDITOR")
            or "nano"
        )
        try:
            with self.app.suspend():
                subprocess.run([editor_cmd, str(self.primary_file)])
        except Exception as exc:
            self.app.notify(f"Editor failed: {exc}", severity="error")
        finally:
            self._load_buffer()

    def action_view_image(self) -> None:
        assets = self.stage.spec.visual_assets
        if not assets:
            self.app.notify("No visual assets for this stage.", severity="warning")
            return
        target = self.campaign.campaign_dir / assets[0].path
        ok, message = open_external_viewer(target)
        self.app.notify(message, severity="information" if ok else "warning")

    def action_go_back(self) -> None:
        self._save_buffer()
        self.app.pop_screen()

    def action_run_eval(self) -> None:
        self._save_buffer()
        text = self.query_one("#editor", TextArea).text
        self._set_feedback("[dim]Running evaluation...[/dim]")
        self._run_evaluation(text)

    @work(exclusive=True, thread=True)
    def _run_evaluation(self, text: str) -> None:
        try:
            evaluator = get_evaluator(self.stage.spec, self.app.config)
            result = evaluator.evaluate(
                self.stage.stage_dir,
                self.stage.spec,
                workspace_dir=self.stage_workspace,
                submission_text=text,
            )
        except Exception as exc:
            self.app.call_from_thread(self._set_feedback, f"[red]Evaluation error: {exc}[/red]")
            return

        if result.self_audit_required:
            self.app.call_from_thread(
                self._push_audit, result.rubric_text or "", result.feedback
            )
            return

        if result.passed and self.stage.spec.boss_gate.enabled:
            self.app.call_from_thread(self._open_boss_gate, result.feedback)
            return

        self.app.call_from_thread(self._finish_evaluation, result)

    def _push_audit(self, rubric_text: str, feedback: str) -> None:
        self.app.push_screen(
            SelfAuditModal(rubric_text, feedback),
            self._on_self_audit,
        )

    def _open_boss_gate(self, feedback: str) -> None:
        self.boss_gate_active = True
        self._set_feedback(
            f"{feedback}\n\n[yellow]Boss gate: explain the concept to "
            "complete this stage.[/yellow]"
        )
        self.app.push_screen(
            BossGateModal(self.stage.spec.boss_gate.prompt),
            self._on_boss_gate,
        )

    def _finish_evaluation(self, result) -> None:
        self._set_feedback(self._format_feedback(result))
        self._finalize_attempt(result.passed, result.score, boss_gate_passed=True)

    def _on_self_audit(self, passed: bool | None) -> None:
        if passed is None:
            self._set_feedback("[dim]Self-audit cancelled.[/dim]")
            return
        self._finalize_attempt(passed, score=1.0 if passed else 0.0, boss_gate_passed=True)
        self._set_feedback(
            "[green]Self-audit: pass recorded.[/green]"
            if passed
            else "[red]Self-audit: needs more work.[/red]"
        )

    def _on_boss_gate(self, answer: str | None) -> None:
        if not answer:
            self.boss_gate_active = False
            self._set_feedback("[dim]Boss gate cancelled.[/dim]")
            return
        self._grade_boss_answer(answer)

    @work(exclusive=True, thread=True)
    def _grade_boss_answer(self, answer: str) -> None:
        self.app.call_from_thread(self._set_feedback, "[dim]Grading boss gate answer...[/dim]")
        try:
            grader = RubricLLMEvaluator(config=self.app.config)
            result = grader.evaluate(
                self.stage.stage_dir,
                self.stage.spec,
                submission_text=answer,
                ground_truth_override=self.stage.stage_dir / self.stage.spec.boss_gate.ground_truth,
            )
        except Exception as exc:
            self.app.call_from_thread(self._set_feedback, f"[red]Boss gate grading error: {exc}[/red]")
            return

        if result.self_audit_required:
            self.app.call_from_thread(
                self._push_audit, result.rubric_text or "", result.feedback
            )
            return

        self.app.call_from_thread(self._finish_boss_grading, result)

    def _finish_boss_grading(self, result) -> None:
        self._set_feedback(self._format_feedback(result))
        self.boss_gate_active = False
        self._finalize_attempt(result.passed, result.score, boss_gate_passed=result.passed)

    def _format_feedback(self, result) -> str:
        color = "green" if result.passed else "red"
        parts = [f"[{color}]{'PASS' if result.passed else 'FAIL'} (score {result.score:.2f})[/{color}]"]
        if result.feedback:
            parts.append(result.feedback)
        if result.red_flags_triggered:
            flags = ", ".join(result.red_flags_triggered)
            parts.append(f"[red]Red flags: {flags}[/red]")
        if result.follow_up_probe:
            parts.append(f"[yellow]Follow-up probe: {result.follow_up_probe}[/yellow]")
        return "\n\n".join(parts)

    def _finalize_attempt(
        self,
        passed: bool,
        score: float,
        boss_gate_passed: bool = True,
    ) -> None:
        self._refresh_hints_used()
        engine = ProgressionEngine(self.app.db)
        outcome = engine.record_attempt(
            self.campaign,
            self.stage_id,
            passed,
            score,
            hints_used=self.hints_used,
            boss_gate_passed=boss_gate_passed,
        )

        if outcome.boss_gate_required:
            self.boss_gate_active = True
            self._set_feedback(
                self.query_one("#feedback", Static).render().plain + "\n\n"
                "[yellow]Stage passed but the boss gate is still open.[/yellow]"
            )
            return

        if outcome.completed:
            StreakEngine(self.app.db).record_activity()
            self.app.sync_state()
            lines = [
                f"[green]Stage complete. +{outcome.xp_gained} XP "
                f"(total {outcome.total_xp}, level {outcome.level}).[/green]"
            ]
            if outcome.newly_unlocked:
                unlocked = ", ".join(outcome.newly_unlocked)
                lines.append(f"[cyan]Newly unlocked: {unlocked}[/cyan]")
            self._set_feedback("\n".join(lines))