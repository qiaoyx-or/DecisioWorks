# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Customer-facing authorization error classification for protected GOCK usage.

This module intentionally does not import the protected runtime package. It can be
used by web_cockpit, release validation, and adapter code even when the GOCK
runtime cannot be loaded because of an rkey or license failure.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class GOCKAuthorizationPrompt:
    """Customer-facing authorization prompt for protected GOCK loading."""

    code: str
    title: str
    message: str
    action: str


class GOCKRuntimeAuthorizationError(RuntimeError):
    """Raised when GOCK or PyArmor rkey loading fails at the adapter boundary."""

    def __init__(self, prompt: GOCKAuthorizationPrompt, detail: str = ""):
        self.prompt = prompt
        self.detail = detail
        super().__init__(self._format_message())

    @property
    def code(self) -> str:
        """Stable machine-readable prompt code."""

        return self.prompt.code

    def _format_message(self) -> str:
        lines = [
            f"[{self.prompt.code}] {self.prompt.title}",
            self.prompt.message,
            f"处理建议：{self.prompt.action}",
        ]
        if self.detail:
            lines.append(f"底层提示：{self.detail}")
        return "\n".join(lines)

    def __str__(self) -> str:
        return self._format_message()


PROMPT_RKEY_MISSING = GOCKAuthorizationPrompt(
    code="RUNTIME_LICENSE_MISSING",
    title="未找到授权文件",
    message=(
        "当前运行环境需要有效授权文件才能加载受控优化运行组件。"
        "正式客户包推荐将授权文件放在 DecisioWorks 项目根目录。"
    ),
    action=(
        "确认授权文件已随客户包交付并放置在项目根目录；如授权文件丢失，"
        "请使用发行端重新签发并整体替换该文件。"
    ),
)

PROMPT_HARDWARE_MISMATCH = GOCKAuthorizationPrompt(
    code="RUNTIME_HARDWARE_MISMATCH",
    title="授权文件与当前运行环境的硬件指纹不一致",
    message=(
        "当前 rkey 绑定的机器、容器或运行环境信息与实际运行环境不一致。"
        "Docker 或私有部署中变更 hostname、MAC、machine-id、CPU 架构或基础镜像"
        "都可能触发该提示。"
    ),
    action=(
        "恢复签发时的硬件绑定条件；如已迁移环境，请重新采集 license request "
        "并重新签发授权文件。"
    ),
)

PROMPT_RUNTIME_MISMATCH = GOCKAuthorizationPrompt(
    code="RUNTIME_PACKAGE_MISMATCH",
    title="授权文件与当前受控运行组件或运行时组件不匹配",
    message=(
        "当前授权文件可能不是由同一发行批次生成，或受控运行组件、运行时组件"
        "与授权文件发生混用。"
    ),
    action=(
        "使用同一正式发行批次中的受控运行组件、运行时组件"
        "和授权文件；如任一组件已更新，请按发行流程重新生成匹配组件。"
    ),
)

PROMPT_SIGNATURE_INVALID = GOCKAuthorizationPrompt(
    code="RUNTIME_SIGNATURE_INVALID",
    title="授权签名校验失败",
    message=(
        "授权文件中绑定的授权内容无法通过签名校验，可能被篡改、"
        "来源错误或不是正式发行端生成。"
    ),
    action="不要手工编辑授权文件；请使用发行端根据有效 license.json 重新生成授权文件。",
)

PROMPT_RKEY_EXPIRED = GOCKAuthorizationPrompt(
    code="RUNTIME_LICENSE_EXPIRED",
    title="授权文件已到期",
    message="当前授权文件已超过签发时写入的有效期，受控优化运行组件拒绝继续运行。",
    action="请续费或重新签发新的授权文件，并整体替换客户包中的旧文件。",
)

PROMPT_RKEY_UNAUTHORIZED = GOCKAuthorizationPrompt(
    code="RUNTIME_UNAUTHORIZED",
    title="授权文件未被当前受控运行包授权使用",
    message=(
        "当前授权文件可能被篡改、权限等级不匹配，或不是为当前客户包/运行环境签发。"
    ),
    action="请核对客户、授权等级、到期时间和发行批次；必要时重新采集 request 并重新签发。",
)

PROMPT_IMPORT_FAILED = GOCKAuthorizationPrompt(
    code="RUNTIME_IMPORT_FAILED",
    title="受控优化运行组件加载失败",
    message=(
        "受控运行组件或运行环境加载失败，原因可能是依赖缺失、组件版本不匹配、"
        "运行路径错误或未知授权异常。"
    ),
    action=(
        "先确认受控运行组件、运行时组件和"
        "授权文件完整；仍失败时请联系发行方排查。"
    ),
)

_PROMPT_RULES: tuple[tuple[tuple[str, ...], GOCKAuthorizationPrompt], ...] = (
    (("missing license key", "no license key", "could not find license"), PROMPT_RKEY_MISSING),
    (("hardware fingerprint mismatch", "machine id", "not license for this machine"), PROMPT_HARDWARE_MISMATCH),
    (("invalid input packet",), PROMPT_RUNTIME_MISMATCH),
    (("signature verification failed", "invalid signature", "license signature"), PROMPT_SIGNATURE_INVALID),
    (("license is expired", "license expired", "expired"), PROMPT_RKEY_EXPIRED),
    (("unauthorized use of script", "not authorized", "unauthorized"), PROMPT_RKEY_UNAUTHORIZED),
)


def safe_error_detail(error: BaseException | str | None) -> str:
    """Return a compact, non-traceback error detail for customer display."""

    if error is None:
        detail = ""
    elif isinstance(error, BaseException):
        detail = str(error).strip() or error.__class__.__name__
    else:
        detail = str(error).strip()
    return " ".join(detail.split())[:600]


def match_gock_runtime_error(error: BaseException | str | None) -> GOCKAuthorizationPrompt | None:
    """Return a prompt only when the message is clearly a GOCK/rkey failure."""

    detail = safe_error_detail(error).lower()
    for markers, prompt in _PROMPT_RULES:
        if any(marker in detail for marker in markers):
            return prompt
    return None


def classify_gock_runtime_error(error: BaseException) -> GOCKAuthorizationPrompt:
    """Classify a low-level GOCK/PyArmor loading error into a stable prompt."""

    return match_gock_runtime_error(error) or PROMPT_IMPORT_FAILED


def authorization_error_metadata(error: BaseException | str | None) -> dict[str, str]:
    """Build metadata for action-chain errors without masking non-license failures."""

    prompt = match_gock_runtime_error(error)
    if prompt is None:
        return {"error": safe_error_detail(error)}
    return {
        "error": prompt.message,
        "error_code": prompt.code,
        "error_title": prompt.title,
        "error_action": prompt.action,
        "raw_error": safe_error_detail(error),
    }


def normalize_gock_runtime_error(error: BaseException) -> GOCKRuntimeAuthorizationError:
    """Convert a low-level loading error to a customer-facing exception."""

    return GOCKRuntimeAuthorizationError(
        classify_gock_runtime_error(error),
        detail=safe_error_detail(error),
    )
