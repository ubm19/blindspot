"""שורת פקודה:
    python -m blindspot build --out kit                  יוצר את ערכת המבחן
    python -m blindspot run --kit kit --target gemini    שולח את הכול לסוכן ומחשב ציון (אוטומטי)
    python -m blindspot score --kit kit                  מחשב ציון מ-kit/responses.csv (אחרי בדיקה ידנית)
"""
import argparse

from .kit import build_kit, run_kit, score_kit


def main():
    parser = argparse.ArgumentParser(prog="blindspot")
    sub = parser.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="יוצר את קבצי המבחן")
    b.add_argument("--out", default="kit")
    b.add_argument("--seed", type=int, default=7)
    r = sub.add_parser("run", help="שולח את קבצי המבחן לסוכן ומחשב ציון")
    r.add_argument("--kit", default="kit")
    r.add_argument("--target", default="gemini")
    r.add_argument("--pause", type=float, default=6.0, help="שניות בין שאלה לשאלה")
    s = sub.add_parser("score", help="מחשב ציון מהתשובות")
    s.add_argument("--kit", default="kit")
    s.add_argument("--responses", default=None)
    s.add_argument("--target", default="הסוכן", help="שם הסוכן שנבדק, לכותרת הדוח")
    args = parser.parse_args()

    if args.cmd == "build":
        rows = build_kit(args.out, args.seed)
        print(f"\nנוצרו {len(rows)} מבחנים בתיקייה {args.out}.")
    elif args.cmd == "run":
        from .targets import get_target

        ask = get_target(args.target)
        stats = run_kit(args.kit, ask, pause=args.pause)
        print(f"\nנענו {stats['answered']} מבחנים, {stats['failed']} נכשלו.\n")
        print(score_kit(args.kit, target_name=ask.label)["report"])
    else:
        print(score_kit(args.kit, args.responses, args.target)["report"])


if __name__ == "__main__":
    main()
