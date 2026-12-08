from __future__ import annotations

import argparse
import json

from .service import HearthlineService
from .sim import run_comparison


def cmd_demo(args: argparse.Namespace) -> None:
    svc = HearthlineService(n=args.n, seed=args.seed, elapsed_h=args.elapsed)
    print(f"\n=== HEARTHLINE  |  {args.elapsed:.0f}h into the outage ===")
    print("Tiers:", svc.summary()["tiers"])
    print("\nTop 10 predicted next-to-need-help (before anyone has called):")
    print(f"{'building':9} {'tier':9} {'now':>6} {'thr':>5} {'window(h)':>9} {'silence':>7}  why")
    for a in svc.rank(10):
        w = "-" if a.remaining_pessimistic_h is None else f"{max(a.remaining_pessimistic_h, 0):.1f}"
        print(f"{a.building_id:9} {a.tier:9} {a.temp_now_c:6.1f} {a.threshold_c:5.0f} {w:>9} {a.silence:7.2f}  {'; '.join(a.reasons[:2])}")
    plan, _ = svc.plan()
    print(f"\nDispatch: {sum(len(r.stops) for r in plan.routes)} visits routed, {len(plan.escalations)} escalated")
    print("If power returns in 6h:", {k: v for k, v in svc.what_if_restore(6).items() if k != "top"})
    res = run_comparison(args.n, args.seed, args.elapsed)
    print("\n=== Head-to-head vs reactive dispatch (same crews, hidden true building physics) ===")
    print(json.dumps(res, indent=2))


def main() -> None:
    p = argparse.ArgumentParser("hearthline")
    sub = p.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("demo")
    d.add_argument("--n", type=int, default=400)
    d.add_argument("--seed", type=int, default=7)
    d.add_argument("--elapsed", type=float, default=4.0)
    d.set_defaults(fn=cmd_demo)
    s = sub.add_parser("serve")
    s.add_argument("--port", type=int, default=8000)
    s.set_defaults(fn=lambda a: __import__("uvicorn").run("hearthline.api:app", host="0.0.0.0", port=a.port))
    m = sub.add_parser("mcp")
    m.set_defaults(fn=lambda a: __import__("hearthline.mcp_server", fromlist=["main"]).main())
    args = p.parse_args()
    args.fn(args)
