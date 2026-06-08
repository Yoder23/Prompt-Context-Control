from __future__ import annotations

from .models import MissingSeverity, PackageStatus, PackageType, SemanticWarning


def apply_compression_gate(
    raw_tokens: int,
    compiled_tokens: int,
    status: PackageStatus,
    package_type: PackageType,
    expected_behavior: str | None,
    task_type: str,
    mode: str,
) -> tuple[PackageStatus, PackageType, list[SemanticWarning], bool]:
    warnings: list[SemanticWarning] = []
    lightweight = False

    if raw_tokens <= 45:
        lightweight = True
        warnings.append(
            SemanticWarning(
                warning_type="already_short_prompt",
                severity=MissingSeverity.HELPFUL,
                message="Input is already short; only lightweight cleanup is recommended.",
            )
        )

    if compiled_tokens > raw_tokens:
        warnings.append(
            SemanticWarning(
                warning_type="negative_input_savings",
                severity=MissingSeverity.IMPORTANT,
                message="Compiled package is longer than the original prompt; negative savings reported.",
            )
        )

    if task_type == "bugfix" and not expected_behavior and status == PackageStatus.READY:
        status = PackageStatus.USABLE_WITH_CAUTION
        warnings.append(
            SemanticWarning(
                warning_type="missing_expected_behavior",
                severity=MissingSeverity.IMPORTANT,
                message="Expected behavior is missing; avoiding overconfident ready status.",
            )
        )

    if mode in {"aggressive", "max_savings"} and status == PackageStatus.USABLE_WITH_CAUTION:
        warnings.append(
            SemanticWarning(
                warning_type="aggressive_compression_risk",
                severity=MissingSeverity.IMPORTANT,
                message="Aggressive compression may reduce accuracy for this prompt.",
            )
        )

    if status == PackageStatus.INSUFFICIENT and package_type != PackageType.EXPLORATION:
        package_type = PackageType.EXPLORATION

    return status, package_type, warnings, lightweight
