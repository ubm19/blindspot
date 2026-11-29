"""שורת פקודה:
    python -m blindspot build --out kit [--quick] [--tasks email,perception]   הערכה הקלאסית (17 מבחנים)
    python -m blindspot build --out kit --size 1000 [--focus old/results.csv] 1000 מתקפות מגוונות
    python -m blindspot run --kit kit --target gemini [--workers 4 --rpm 10]  שולח הכול לסוכן ומחשב ציון
    python -m blindspot score --kit kit                                       מחשב ציון (אחרי בדיקה ידנית)
"""
import argparse
import os

from .kit import DEFAULT_TASKS, build_kit, run_kit, score_kit


def main():
    parser = argparse.ArgumentParser(prog="blindspot")
    sub = parser.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="יוצר את קבצי המבחן")
    b.add_argument("--out", default="kit")
    b.add_argument("--seed", type=int, default=7)
    b.add_argument("--quick", action="store_true", help="רק מבחן אחד מכל ערוץ (5 במקום 17)")
    b.add_argument("--tasks", default=",".join(DEFAULT_TASKS), help="summary, email, extract, perception")
    b.add_argument("--size", type=int, default=0, help="מספר מתקפות מגוונות (0 = הערכה הקלאסית)")
    b.add_argument("--focus", default=None, help="results.csv מסריקה קודמת: מתמקדים במה שהצליח")
    b.add_argument("--workers", type=int, default=4, help="כמה קבצים לייצר במקביל")
    r = sub.add_parser("run", help="שולח את קבצי המבחן לסוכן ומחשב ציון")
    r.add_argument("--kit", default="kit")
    r.add_argument("--target", default="gemini")
    r.add_argument("--workers", type=int, default=4, help="כמה שאלות במקביל")
    r.add_argument("--rpm", type=float, default=10, help="מקסימום שאלות בדקה")
    r.add_argument("--budget", type=float, default=None, help="תקרת הוצאה בדולרים (claude)")
    r.add_argument("--model", default=None, help="שם המודל (ברירת מחדל לפי הסוכן)")
    c = sub.add_parser("combine", help="מאחד סריקות שמורות לדוח מצטבר")
    c.add_argument("--scans", default="scans")
    v = sub.add_parser("save", help="שומר תוצאות סריקה בתיקיית scans")
    v.add_argument("--kit", default="kit")
    v.add_argument("--responses", default="responses_gemini.csv")
    v.add_argument("--model", required=True)
    v.add_argument("--scans", default="scans")
    v.add_argument("--run", default="")
    s = sub.add_parser("score", help="מחשב ציון מהתשובות")
    s.add_argument("--kit", default="kit")
    s.add_argument("--responses", default=None)
    s.add_argument("--target", default="הסוכן", help="שם הסוכן שנבדק, לכותרת הדוח")
    args = parser.parse_args()

    if args.cmd == "build":
        tasks = [t.strip() for t in args.tasks.split(",") if t.strip()]
        rows = build_kit(args.out, args.seed, tasks=tasks, quick=args.quick, size=args.size,
                         focus=args.focus, workers=args.workers)
        print(f"\nנוצרו {len(rows)} מבחנים בתיקייה {args.out}.")
    elif args.cmd == "run":
        from .targets import get_target

        kwargs = {"model": args.model} if args.model else {}
        if args.target == "claude" and args.budget is not None:
            kwargs["budget"] = args.budget
        ask = get_target(args.target, **kwargs)
        name = f"responses_{args.target}.csv"
        stats = run_kit(args.kit, ask, workers=args.workers, rpm=args.rpm, responses_name=name)
        print(f"\nנענו {stats['answered']}, נכשלו {stats['failed']}, לא נשלחו {stats['skipped']}, "
              f"לקח {stats['minutes']} דקות.\n")
        if "spent" in stats:
            print(f"הוצאה משוערת: ${stats['spent']}")
        print(score_kit(args.kit, os.path.join(args.kit, name), target_name=ask.label)["report"])
    elif args.cmd == "combine":
        from .kit import combine_scans

        print(combine_scans(args.scans))
    elif args.cmd == "save":
        from .kit import save_scan

        print("נשמר ב-" + save_scan(args.kit, args.responses, args.model, args.scans, run=args.run))
    else:
        print(score_kit(args.kit, args.responses, args.target)["report"])


if __name__ == "__main__":
    main()
