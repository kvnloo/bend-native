"""Native Bend integration, distributed independently of Hermes core."""

from __future__ import annotations

from pathlib import Path

from .service import BEND_VERIFY_SCHEMA, BendService
from .commands import run, setup_parser
from .laws_gate import LawsGate
from .pure_run import _RUN_SCHEMA, handler as run_handler
from .stack.bridge import Stack, setup_parser as stack_parser, run as stack_run
from .stack.observer import _HOOKS


def register(ctx) -> None:
    service = BendService(ctx)
    stack = Stack(ctx)
    gate = LawsGate(ctx)
    observe_tool = stack.callback('pre_tool_call')

    def pre_tool_call(*, tool_name=None, args=None, **payload):
        denial, events = gate.evaluate(tool_name, args)
        observe_tool(tool_name=tool_name, args=args, bend_laws=events, **payload)
        return denial

    for event in (*_HOOKS, 'post_llm_call'):
        ctx.register_hook(event, pre_tool_call if event == 'pre_tool_call' else stack.callback(event))
    ctx.register_cli_command(name='z0', help='z0intelligence stack evidence and runtime',
                             setup_fn=stack_parser, handler_fn=lambda args: stack_run(stack, args))
    ctx.register_skill('z0-stack', Path(__file__).parent / 'skills/z0-stack/SKILL.md',
                       description='Observe Hermes, build source-backed state and use the existing z0 runtime.')
    ctx.on_unload(stack.close)
    ctx.register_tool(
        name="bend_verify",
        toolset="bend",
        schema=BEND_VERIFY_SCHEMA,
        handler=service.handle,
        emoji="✓",
    )
    ctx.register_tool(name='bend_run', toolset='bend', schema=_RUN_SCHEMA,
                      handler=run_handler(service), emoji='λ')
    ctx.register_cli_command(name="bend", help="Bend proof verification",
                             setup_fn=setup_parser, handler_fn=lambda args: run(service, args))
    ctx.register_skill("workflow", Path(__file__).parent / "skills/bend-workflow/SKILL.md",
                       description="Write Bend laws and proofs, verify edits, and interpret scoped receipts.")
    ctx.register_skill('laws', Path(__file__).parent / 'skills/bend-laws/SKILL.md',
                       description='Author and qualify a finite tool-call law.')
    ctx.on_unload(service.close)
