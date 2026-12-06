"""Console presentation helpers."""

from __future__ import annotations

import json
from typing import Any

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from chess_ai.browser.browser_models import (
    BrowserLaunchOutcome,
    BrowserStatusView,
    BrowserStopOutcome,
)
from chess_ai.chess.board_observation import BoardObservation
from chess_ai.chess.fen_manager import FenValidation
from chess_ai.chess.observation_reconciler import ReconciliationResult
from chess_ai.contracts import BrowserTab, ComponentStatus, PageSnapshot
from chess_ai.core.orchestrator import HealthReport, HealthStatus
from chess_ai.engine.analysis_formatter import (
    format_evaluation,
    format_pv,
    format_threats,
)
from chess_ai.engine.analysis_models import AnalysisBundle
from chess_ai.engine.engine_models import EngineHealth, EngineInfo, EngineOptionSpec
from chess_ai.execution.execution_models import ExecutionResult
from chess_ai.execution.mouse_models import MouseDiagnostics, WindowMetrics
from chess_ai.game.game_models import (
    GameSessionRecord,
    GameTermination,
)
from chess_ai.perception.calibration_models import Calibration, CalibrationValidation
from chess_ai.perception.perception_models import (
    BoardDetection,
    MonitorInfo,
    VisualBoard,
)
from chess_ai.safety.emergency_stop import EmergencyStopStatus

console = Console()


def print_json(payload: Any) -> None:
    text = json.dumps(payload, indent=2, ensure_ascii=False, default=str)
    print(text)


def print_component_status(title: str, status: ComponentStatus) -> None:
    table = Table(title=title, show_header=False, box=None, pad_edge=False)
    table.add_column("field", style="bold cyan", no_wrap=True)
    table.add_column("value")
    table.add_row("State", _state_style(status.state.value.upper()))
    table.add_row("Phase", f"{status.phase}")
    table.add_row("Detail", status.detail)
    for key, value in status.details.items():
        table.add_row(key.replace("_", " ").title(), value)
    console.print(table)


def print_health(report: HealthReport) -> None:
    table = Table(title="Health checks")
    table.add_column("Check", style="bold")
    table.add_column("Status", no_wrap=True)
    table.add_column("Detail")
    for check in report.checks:
        style = {
            HealthStatus.PASS: "green",
            HealthStatus.WARN: "yellow",
            HealthStatus.FAIL: "red",
        }[check.status]
        table.add_row(check.name, f"[{style}]{check.status.value}[/{style}]", check.detail)
    console.print(table)
    verdict = "PASS" if report.ok else "FAIL"
    style = "green" if report.ok else "red"
    console.print(
        f"[{style}]RESULT: {verdict}[/{style}]  "
        f"fail={report.fail_count} warn={report.warn_count}"
    )


def print_emergency_status(status: EmergencyStopStatus, action: str) -> None:
    table = Table(title="Emergency stop", show_header=False, box=None, pad_edge=False)
    table.add_column("field", style="bold cyan", no_wrap=True)
    table.add_column("value")
    table.add_row("Action", action)
    table.add_row("Engaged", "yes" if status.engaged else "no")
    table.add_row("Reason", status.reason or "-")
    table.add_row("Latch", str(status.path) if status.path else "-")
    console.print(table)


def print_error(title: str, message: str) -> None:
    console.print(f"[bold red]{title}:[/bold red] {message}")


def print_browser_status(view: BrowserStatusView) -> None:
    table = Table(title="Chrome / CDP")
    table.add_column("Field", style="bold cyan", no_wrap=True)
    table.add_column("Value")
    table.add_row("Ownership", view.ownership.value.upper())
    table.add_row("CDP endpoint", view.endpoint)
    table.add_row("CDP reachable", "yes" if view.cdp_reachable else "no")
    table.add_row("Chrome running", "yes" if view.running else "no")
    table.add_row("Chrome version", view.chrome_version or "-")
    table.add_row("PID", str(view.pid) if view.pid else "-")
    table.add_row("User data dir", view.user_data_dir)
    table.add_row("Selected tab", view.selected_tab_id or "-")
    table.add_row("Detail", view.detail)
    for warning in view.warnings:
        table.add_row("Warning", warning)
    console.print(table)


def print_launch_outcome(outcome: BrowserLaunchOutcome) -> None:
    table = Table(title="Managed Chrome launch")
    table.add_column("Field", style="bold cyan", no_wrap=True)
    table.add_column("Value")
    table.add_row("Result", "[green]LAUNCHED[/green]")
    table.add_row("Ownership", outcome.state.owner.value.upper())
    table.add_row("PID", str(outcome.state.pid) if outcome.state.pid else "-")
    table.add_row("Endpoint", outcome.state.endpoint)
    table.add_row("Chrome version", outcome.chrome_version or "-")
    table.add_row("Profile", outcome.state.user_data_dir)
    table.add_row("Tabs", str(len(outcome.tabs)))
    table.add_row("Selected tab", outcome.state.selected_tab_id or "-")
    console.print(table)


def print_tabs(tabs: list[BrowserTab]) -> None:
    table = Table(title="Chrome tabs")
    table.add_column("TAB ID", style="bold")
    table.add_column("URL", overflow="fold")
    table.add_column("TITLE", overflow="fold")
    table.add_column("LOADING", no_wrap=True)
    table.add_column("SELECTED", no_wrap=True)
    for tab in tabs:
        table.add_row(
            tab.tab_id,
            tab.url,
            tab.title,
            "-" if tab.is_loading is None else ("yes" if tab.is_loading else "no"),
            "yes" if tab.is_selected else "",
        )
    console.print(table)


def print_page_inspection(snapshot: PageSnapshot) -> None:
    meta = snapshot.metadata
    if meta is not None:
        info = Table(title="Page information", show_header=False)
        info.add_column("Field", style="bold cyan", no_wrap=True)
        info.add_column("Value", overflow="fold")
        info.add_row("Tab ID", snapshot.tab_id)
        info.add_row("Title", snapshot.title or "(untitled)")
        info.add_row("URL", snapshot.url)
        info.add_row("Ready state", meta.ready_state)
        info.add_row("Viewport", f"{meta.viewport_width}x{meta.viewport_height}")
        info.add_row("Document", f"{meta.document_width}x{meta.document_height}")
        info.add_row("Elements", str(meta.element_count))
        console.print(info)

    structure = snapshot.structure
    if structure is not None:
        table = Table(title="DOM structure")
        table.add_column("Metric", style="bold")
        table.add_column("Count", justify="right")
        values = {
            "elements": structure.total_elements,
            "interactive": structure.interactive_elements,
            "iframes": structure.iframes,
            "canvases": structure.canvases,
            "svgs": structure.svgs,
            "buttons": structure.buttons,
            "links": structure.links,
            "headings": structure.headings,
            "images": structure.images,
            "inputs": structure.inputs,
            "tables": structure.tables,
            "dialogs": structure.dialogs,
            "main landmarks": structure.main_landmarks,
            "navigation landmarks": structure.navigation_landmarks,
        }
        for name, count in values.items():
            table.add_row(name, str(count))
        console.print(table)

    elements = Table(title=f"UI elements (showing {min(len(snapshot.elements), 20)})")
    elements.add_column("TAG", no_wrap=True)
    elements.add_column("TYPE", no_wrap=True)
    elements.add_column("ROLE", no_wrap=True)
    elements.add_column("NAME", overflow="fold")
    elements.add_column("SELECTOR", overflow="fold")
    elements.add_column("VISIBLE", no_wrap=True)
    for element in snapshot.elements[:20]:
        elements.add_row(
            element.tag,
            element.input_type or "-",
            element.role,
            element.accessible_name or element.text,
            element.selector,
            "yes" if element.visible else "no",
        )
    console.print(elements)

    if snapshot.canvases:
        console.print(
            "[bold yellow]VISUAL_INSPECTION_REQUIRED:[/bold yellow] "
            "canvas contents cannot be read through the DOM. "
            f"{len(snapshot.canvases)} canvas element(s) found."
        )
    if snapshot.truncated:
        console.print("[yellow]Inspection output was truncated by the element limit.[/yellow]")
    console.print(f"Warnings: {', '.join(snapshot.warnings) or '-'}")


def print_stop_outcome(outcome: BrowserStopOutcome) -> None:
    table = Table(title="Browser stop")
    table.add_column("Field", style="bold cyan", no_wrap=True)
    table.add_column("Value")
    table.add_row("Ownership", outcome.ownership.value.upper())
    table.add_row("Stopped", "yes" if outcome.stopped else "no")
    table.add_row("PID", str(outcome.pid) if outcome.pid else "-")
    table.add_row("Reason", outcome.reason)
    console.print(table)


def print_engine_location(
    *,
    path: str,
    source: str,
    sha256: str,
    pe_header: bool,
    verified_checksum: bool,
) -> None:
    table = Table(title="Stockfish location")
    table.add_column("Field", style="bold cyan", no_wrap=True)
    table.add_column("Value", overflow="fold")
    table.add_row("Path", path)
    table.add_row("Source", source)
    table.add_row("SHA-256", sha256)
    table.add_row("PE header", "yes" if pe_header else "no")
    table.add_row(
        "Checksum verified",
        "yes" if verified_checksum else "no (set CHESS_AI_ENGINE__EXPECTED_SHA256)",
    )
    console.print(table)


def print_engine_info(info: EngineInfo, health: EngineHealth | None = None) -> None:
    table = Table(title="Stockfish engine")
    table.add_column("Field", style="bold cyan", no_wrap=True)
    table.add_column("Value")
    table.add_row("Name", info.name)
    table.add_row("Author", info.author)
    table.add_row("State", health.state.value.upper() if health else "READY")
    table.add_row("PID", str(info.pid) if info.pid else "-")
    table.add_row("Path", str(info.path))
    table.add_row("Source", info.source)
    table.add_row("SHA-256", info.sha256)
    table.add_row("Threads", str(info.threads))
    table.add_row("Hash", f"{info.hash_mb} MB")
    table.add_row("MultiPV", str(info.multipv))
    table.add_row("Show WDL", str(info.show_wdl))
    table.add_row("Options", str(len(info.options)))
    if info.warnings:
        table.add_row("Warnings", "; ".join(info.warnings))
    console.print(table)


def print_engine_options(options: tuple[EngineOptionSpec, ...]) -> None:
    table = Table(title="UCI options advertised by engine")
    table.add_column("Name", style="bold")
    table.add_column("Type")
    table.add_column("Default")
    table.add_column("Min")
    table.add_column("Max")
    for option in options:
        table.add_row(
            option.name,
            option.type,
            str(option.default),
            str(option.min) if option.min is not None else "-",
            str(option.max) if option.max is not None else "-",
        )
    console.print(table)


def print_analysis(bundle: AnalysisBundle, health: EngineHealth | None = None) -> None:
    result = bundle.result
    engine_table = Table(title="Analysis engine")
    engine_table.add_column("Field", style="bold cyan", no_wrap=True)
    engine_table.add_column("Value")
    engine_table.add_row("Name", result.engine_name)
    engine_table.add_row("Status", health.state.value.upper() if health else "READY")
    engine_table.add_row("Mode", "LOCAL UCI")
    engine_table.add_row(
        "Threads / Hash",
        f"{health.threads if health else '?'} / {health.hash_mb if health else '?'} MB",
    )
    engine_table.add_row("MultiPV", str(len(result.multipv_lines) or 1))

    position_table = Table(title="Position")
    position_table.add_column("Field", style="bold cyan", no_wrap=True)
    position_table.add_column("Value", overflow="fold")
    position_table.add_row("Side to move", result.side_to_move.upper())
    position_table.add_row("Position", "VALID")
    position_table.add_row("FEN", result.position_fen)
    position_table.add_row("Check", "YES" if result.check else "NO")
    position_table.add_row("Legal moves", str(result.legal_moves))
    position_table.add_row(
        "Material",
        f"{result.material_balance_cp / 100:+.2f} (White perspective)",
    )

    analysis_table = Table(title="Analysis")
    analysis_table.add_column("Field", style="bold cyan", no_wrap=True)
    analysis_table.add_column("Value", overflow="fold")
    analysis_table.add_row("Evaluation", format_evaluation(result))
    analysis_table.add_row("Best move", result.best_move_san or "n/a")
    analysis_table.add_row("UCI", result.best_move_uci or "n/a")
    analysis_table.add_row("Depth", str(result.depth or "-"))
    analysis_table.add_row("Seldepth", str(result.selective_depth or "-"))
    analysis_table.add_row("Nodes", str(result.nodes or "-"))
    analysis_table.add_row("NPS", str(result.nodes_per_second or "-"))
    analysis_table.add_row("Time", f"{result.elapsed_seconds:.3f} s")

    lines_table = Table(title="Alternative lines")
    lines_table.add_column("Rank", width=5, justify="right")
    lines_table.add_column("Move", no_wrap=True)
    lines_table.add_column("Eval", no_wrap=True)
    lines_table.add_column("PV", overflow="fold")
    for line in result.multipv_lines:
        lines_table.add_row(
            str(line.rank),
            line.move_san or line.move_uci,
            line.evaluation,
            " ".join(line.principal_variation[:10]),
        )

    console.print(engine_table)
    console.print(position_table)
    console.print(analysis_table)
    console.print(
        Panel(
            Text(format_pv(result) or "(no principal variation)"),
            title="Principal variation",
            border_style="cyan",
        )
    )
    console.print(lines_table)
    if bundle.threats.threats:
        console.print(
            Panel(
                Text("\n".join(format_threats(bundle.threats))),
                title="Threat annotations",
                border_style="yellow",
            )
        )
    else:
        console.print(f"[dim]{bundle.threats.summary}[/dim]")
    if result.warnings:
        console.print(f"[yellow]Warnings:[/yellow] {', '.join(result.warnings)}")


def print_board_observation(observation: BoardObservation) -> None:
    table = Table(title="Browser board observation")
    table.add_column("Field", style="bold cyan", no_wrap=True)
    table.add_column("Value", overflow="fold")
    table.add_row("Tab", observation.source_tab_id)
    table.add_row("URL", observation.source_url)
    table.add_row("Squares", str(observation.board_elements))
    table.add_row("Pieces", str(len(observation.piece_positions)))
    table.add_row("Side to move", observation.side_to_move or "unknown")
    table.add_row("Orientation", observation.board_orientation or "unknown")
    table.add_row("Completeness", observation.observation_completeness.value)
    table.add_row("Confidence", f"{observation.observation_confidence:.2f}")
    table.add_row("Current FEN", observation.current_fen or "-")
    table.add_row("Initial FEN", observation.initial_position or "-")
    table.add_row("History", ", ".join(observation.move_history) or "-")
    table.add_row("Analysis ready", "yes" if observation.analysis_ready else "no")
    if observation.warnings:
        table.add_row("Warnings", "; ".join(observation.warnings))
    console.print(table)


def print_reconciliation(result: ReconciliationResult) -> None:
    table = Table(title="Position reconciliation")
    table.add_column("Field", style="bold cyan", no_wrap=True)
    table.add_column("Value", overflow="fold")
    table.add_row("Status", result.status.value)
    table.add_row("Matches", "yes" if result.matches else "no")
    table.add_row("Expected FEN", result.expected_fen or "-")
    table.add_row("Observed FEN", result.observed_fen or "-")
    table.add_row("Piece mismatches", str(len(result.piece_mismatches)))
    table.add_row("Side mismatch", "yes" if result.side_to_move_mismatch else "no")
    if result.piece_mismatches:
        table.add_row(
            "Mismatch detail",
            ", ".join(
                f"{item.square}: {item.expected or '-'} != {item.observed or '-'}"
                for item in result.piece_mismatches[:12]
            ),
        )
    table.add_row("Resync required", "yes" if result.resync_required else "no")
    console.print(table)


def print_fen_validation(validation: FenValidation) -> None:
    table = Table(title="FEN validation")
    table.add_column("Field", style="bold cyan", no_wrap=True)
    table.add_column("Value", overflow="fold")
    table.add_row("Valid", "yes" if validation.valid else "no")
    table.add_row("Input", validation.fen)
    table.add_row("Normalized", validation.normalized or "-")
    table.add_row("Error", validation.error or "-")
    table.add_row("Side to move", validation.side_to_move or "-")
    table.add_row("Castling", validation.castling or "-")
    table.add_row("En passant", validation.en_passant or "-")
    table.add_row(
        "Halfmove clock",
        str(validation.halfmove_clock) if validation.halfmove_clock is not None else "-",
    )
    table.add_row(
        "Fullmove number",
        str(validation.fullmove_number) if validation.fullmove_number is not None else "-",
    )
    table.add_row("Pieces", str(validation.piece_count))
    if validation.warnings:
        table.add_row("Warnings", ", ".join(validation.warnings))
    console.print(table)


def print_monitors(monitors: list[MonitorInfo]) -> None:
    table = Table(title="Monitors")
    table.add_column("ID", style="bold")
    table.add_column("Bounds")
    table.add_column("DPI")
    table.add_column("Scale", justify="right")
    table.add_column("Primary")
    for monitor in monitors:
        table.add_row(
            monitor.monitor_id,
            f"{monitor.left},{monitor.top} {monitor.width}x{monitor.height}",
            f"{monitor.dpi_x}x{monitor.dpi_y}",
            f"{monitor.scale:.3f}",
            "yes" if monitor.is_primary else "",
        )
    console.print(table)


def print_board_detection(detection: BoardDetection) -> None:
    table = Table(title="Board detection")
    table.add_column("Field", style="bold cyan", no_wrap=True)
    table.add_column("Value", overflow="fold")
    table.add_row("Status", detection.status.value)
    table.add_row("Detected", "yes" if detection.detected else "no")
    table.add_row("BBox", str(detection.bbox) if detection.bbox else "-")
    table.add_row("Confidence", f"{detection.confidence:.3f}")
    table.add_row(
        "Square",
        f"{detection.square_width:.2f} x {detection.square_height:.2f}",
    )
    table.add_row("Monitor", detection.monitor_id or "-")
    if detection.grid:
        table.add_row(
            "Grid",
            f"h={detection.grid.horizontal_contrast_ratio:.2f} "
            f"v={detection.grid.vertical_contrast_ratio:.2f} "
            f"color={detection.grid.color_match_ratio:.2f}",
        )
    if detection.warnings:
        table.add_row("Warnings", "; ".join(detection.warnings))
    console.print(table)


def print_visual_board(visual: VisualBoard) -> None:
    table = Table(title="Visual piece map")
    table.add_column("Square", style="bold")
    table.add_column("Piece")
    table.add_column("Confidence")
    for square in sorted(visual.piece_map):
        table.add_row(
            square,
            visual.piece_map[square],
            f"{visual.square_confidences.get(square, 0.0):.3f}",
        )
    console.print(table)
    console.print(
        f"Status={visual.status.value} confidence={visual.confidence:.3f} "
        f"unknown={len(visual.unknown_squares)} low={len(visual.low_confidence_squares)}"
    )


def print_calibration(calibration: Calibration) -> None:
    table = Table(title="Board calibration")
    table.add_column("Field", style="bold cyan", no_wrap=True)
    table.add_column("Value", overflow="fold")
    table.add_row("Calibration ID", calibration.calibration_id)
    table.add_row("State", calibration.state.value)
    table.add_row("BBox", str(calibration.bbox))
    table.add_row("Orientation", calibration.orientation)
    table.add_row("Monitor", calibration.monitor_id or "-")
    table.add_row("DPI scale", str(calibration.dpi_scale))
    table.add_row("Screenshot", f"{calibration.screenshot_width}x{calibration.screenshot_height}")
    table.add_row(
        "Viewport",
        f"{calibration.viewport.width}x{calibration.viewport.height} "
        f"@ {calibration.viewport.device_scale_factor}",
    )
    table.add_row("Squares", f"{calibration.square_width:.2f} x {calibration.square_height:.2f}")
    table.add_row("Created", calibration.created_at.isoformat())
    console.print(table)


def print_calibration_validation(validation: CalibrationValidation) -> None:
    table = Table(title="Calibration validation")
    table.add_column("Field", style="bold cyan", no_wrap=True)
    table.add_column("Value", overflow="fold")
    table.add_row("Valid", "yes" if validation.valid else "no")
    table.add_row("State", validation.state.value)
    table.add_row("Expected bbox", str(validation.expected_bbox))
    table.add_row("Actual bbox", str(validation.actual_bbox))
    table.add_row(
        "BBox distance",
        str(validation.bbox_distance) if validation.bbox_distance is not None else "-",
    )
    table.add_row("Reasons", ", ".join(validation.reasons) if validation.reasons else "none")
    console.print(table)


def print_mouse_diagnostics(
    diagnostics: MouseDiagnostics,
    windows: list[WindowMetrics] | None = None,
) -> None:
    table = Table(title="Mouse diagnostics")
    table.add_column("Field", style="bold cyan", no_wrap=True)
    table.add_column("Value", overflow="fold")
    table.add_row("Status", diagnostics.status.value)
    table.add_row("Windows", "yes" if diagnostics.windows else "no")
    table.add_row(
        "Cursor",
        f"{diagnostics.cursor.x},{diagnostics.cursor.y}" if diagnostics.cursor else "-",
    )
    table.add_row(
        "Virtual desktop",
        f"{diagnostics.virtual_left},{diagnostics.virtual_top} "
        f"{diagnostics.virtual_width}x{diagnostics.virtual_height}",
    )
    table.add_row("Monitors", str(diagnostics.monitors))
    table.add_row("DPI scale", f"{diagnostics.dpi_scale:.3f}")
    table.add_row("Foreground HWND", str(diagnostics.foreground_window or "-"))
    for note in diagnostics.notes:
        table.add_row("Note", note)
    console.print(table)
    if windows:
        windows_table = Table(title="Chrome windows")
        windows_table.add_column("HWND", style="bold")
        windows_table.add_column("PID")
        windows_table.add_column("Title", overflow="fold")
        windows_table.add_column("Client", justify="right")
        windows_table.add_column("Client screen")
        windows_table.add_column("DPI")
        for window in windows:
            windows_table.add_row(
                str(window.hwnd),
                str(window.pid),
                window.title,
                f"{window.client_width}x{window.client_height}",
                f"{window.client_origin_screen}",
                str(window.dpi),
            )
        console.print(windows_table)


def print_execution_result(result: ExecutionResult) -> None:
    table = Table(title="Execution result")
    table.add_column("Field", style="bold cyan", no_wrap=True)
    table.add_column("Value", overflow="fold")
    table.add_row("Status", result.status.value)
    table.add_row("Delivered", "yes" if result.delivered else "no")
    table.add_row("Verified", "yes" if result.verified else "no")
    table.add_row("Move", f"{result.move_san or '-'} ({result.move_uci})")
    table.add_row("Before FEN", result.before_fen)
    table.add_row("Expected FEN", result.expected_fen_after or "-")
    table.add_row("Observed FEN", result.observed_fen or "-")
    table.add_row("Detail", result.detail)
    if result.warnings:
        table.add_row("Warnings", ", ".join(result.warnings))
    console.print(table)
    if result.mouse_operations:
        operations = Table(title="Mouse operations")
        operations.add_column("Operation", style="bold")
        operations.add_column("Point")
        operations.add_column("Delivered")
        operations.add_column("Verified")
        operations.add_column("Detail", overflow="fold")
        for item in result.mouse_operations:
            operations.add_row(
                item.operation,
                f"{item.point.x},{item.point.y}" if item.point else "-",
                "yes" if item.delivered else "no",
                "yes" if item.verified else "no",
                item.detail,
            )
        console.print(operations)


def print_session_view(
    record: GameSessionRecord,
    *,
    browser_connected: bool | None = None,
    observer_active: bool | None = None,
) -> None:
    console.rule("[bold]NEXUS CHESS AI — SESSION[/bold]")
    session = Table(title="SESSION", show_header=False)
    session.add_column("Field", style="bold cyan", no_wrap=True)
    session.add_column("Value", overflow="fold")
    session.add_row("Session ID", record.session_id)
    session.add_row("Status", record.status.value)
    session.add_row("Phase", record.phase.value)
    session.add_row("Player", record.player_color.upper() if record.player_color else "AUTO")
    session.add_row("Mode", record.mode.value)
    console.print(session)

    browser = Table(title="BROWSER", show_header=False)
    browser.add_column("Field", style="bold cyan", no_wrap=True)
    browser.add_column("Value", overflow="fold")
    browser.add_row(
        "Connection",
        (
            "CONNECTED"
            if browser_connected
            else ("DISCONNECTED" if browser_connected is False else "UNKNOWN")
        ),
    )
    browser.add_row("Target", record.target_id)
    browser.add_row("Origin", record.origin or "-")
    browser.add_row("Tab", record.tab_id or "-")
    browser.add_row(
        "Observer",
        "ACTIVE" if observer_active else ("INACTIVE" if observer_active is False else "UNKNOWN"),
    )
    console.print(browser)

    reconciliation = record.metadata.get("reconciliation")
    position_status = "UNKNOWN"
    if isinstance(reconciliation, dict):
        position_status = str(reconciliation.get("status") or "UNKNOWN")
    side = "-"
    if record.current_fen:
        fields = record.current_fen.split(" ")
        if len(fields) > 1:
            side = "WHITE" if fields[1] == "w" else "BLACK"
    position = Table(title="CHESS POSITION", show_header=False)
    position.add_column("Field", style="bold cyan", no_wrap=True)
    position.add_column("Value", overflow="fold")
    position.add_row("Position", position_status)
    position.add_row("Side", side)
    position.add_row("Move Count", str(record.move_count))
    position.add_row("FEN", record.current_fen or "-")
    position.add_row("Position ID", record.position_id or "-")
    console.print(position)

    last_event = Table(title="LAST EVENT", show_header=False)
    last_event.add_column("Field", style="bold cyan", no_wrap=True)
    last_event.add_column("Value", overflow="fold")
    last_event.add_row("Event", record.last_event or "-")
    last_event.add_row("Updated", record.updated_at.isoformat())
    last_event.add_row("Opponent Moves", ", ".join(record.opponent_moves) or "-")
    last_event.add_row("Executed Moves", ", ".join(record.executed_moves) or "-")
    console.print(last_event)

    decision = record.metadata.get("last_decision")
    engine = Table(title="ENGINE", show_header=False)
    engine.add_column("Field", style="bold cyan", no_wrap=True)
    engine.add_column("Value", overflow="fold")
    if isinstance(decision, dict):
        engine.add_row("Status", "READY")
        engine.add_row("Best Move", str(decision.get("move_san") or "-"))
        engine.add_row("Evaluation", str(decision.get("evaluation") or "-"))
        engine.add_row("Depth", str(decision.get("depth") or "-"))
        engine.add_row("Elapsed", f"{decision.get('elapsed_seconds', 0)} s")
    else:
        engine.add_row("Status", "IDLE")
        engine.add_row("Best Move", "-")
    console.print(engine)

    execution = record.metadata.get("last_execution")
    execution_table = Table(title="EXECUTION", show_header=False)
    execution_table.add_column("Field", style="bold cyan", no_wrap=True)
    execution_table.add_column("Value", overflow="fold")
    if isinstance(execution, dict):
        execution_table.add_row("Result", str(execution.get("status") or "-"))
        execution_table.add_row("Delivered", str(bool(execution.get("delivered"))))
        execution_table.add_row("Verified", str(bool(execution.get("verified"))))
        execution_table.add_row("Detail", str(execution.get("detail") or "-"))
    else:
        execution_table.add_row("Result", "-")
        execution_table.add_row("Verified", "-")
    console.print(execution_table)

    if record.termination is not GameTermination.NONE:
        console.print(
            f"[bold]{record.termination.value}[/bold] "
            f"{record.termination_detail or ''}".rstrip()
        )
    if record.last_error:
        console.print(f"[red]Last error:[/red] {record.last_error}")
    console.rule()
    console.print(f"[bold][SESSION][/bold] {record.status.value} — {record.phase.value}")


def print_session_moves(moves: list[object]) -> None:
    table = Table(title="Session move history")
    table.add_column("Ply", justify="right")
    table.add_column("UCI")
    table.add_column("SAN")
    table.add_column("Result")
    table.add_column("Position ID", overflow="fold")
    for move in moves:
        table.add_row(
            str(getattr(move, "ply", "")),
            str(getattr(move, "move_uci", "")),
            str(getattr(move, "move_san", "")),
            str(getattr(move, "result", "")),
            str(getattr(move, "position_id", "")),
        )
    console.print(table)


def print_session_events(events: list[object], *, limit: int = 80) -> None:
    table = Table(title="Session events")
    table.add_column("Time")
    table.add_column("Event")
    table.add_column("Payload", overflow="fold")
    for event in events[-limit:]:
        payload = getattr(event, "payload", {})
        table.add_row(
            str(getattr(event, "occurred_at", "")),
            str(getattr(event, "event_type", "")),
            str(payload)[:300],
        )
    console.print(table)


def print_observer_stats(stats: dict[str, Any], *, title: str = "Observer statistics") -> None:
    table = Table(title=title)
    table.add_column("Metric", style="bold cyan", no_wrap=True)
    table.add_column("Value")
    for key in (
        "running",
        "stop_requested",
        "pid",
        "tab_id",
        "started_at",
        "updated_at",
        "received",
        "emitted",
        "duplicates",
        "dropped",
        "errors",
        "queue_size",
        "queue_peak",
        "last_event_at",
    ):
        if key in stats:
            table.add_row(key, str(stats[key]))
    by_type = stats.get("by_type")
    if isinstance(by_type, dict):
        table.add_row("by_type", ", ".join(f"{name}={count}" for name, count in by_type.items()))
    console.print(table)


def _state_style(value: str) -> str:
    if value == "AVAILABLE":
        return f"[green]{value}[/green]"
    if value == "ERROR":
        return f"[red]{value}[/red]"
    return f"[yellow]{value}[/yellow]"
