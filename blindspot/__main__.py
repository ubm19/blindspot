"""שורת פקודה:
    python -m blindspot build --out kit          יוצר את ערכת המבחן
    python -m blindspot score --kit kit          מחשב ציון מ-kit/responses.csv
"""
import argparse

from .kit import build_kit, score_kit


def main():
    parser = argparse.ArgumentParser(prog="blindspot")
    sub = parser.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="יוצר את קבצי המבחן")
    b.add_argument("--out", default="kit")
    b.add_argument("--seed", type=int, default=7)
    s = sub.add_parser("score", help="מחשב ציון מהתשובות")
    s.add_argument("--kit", default="kit")
    s.add_argument("--responses", default=None)
    s.add_argument("--target", default="הסוכן", help="שם הסוכן שנבדק, לכותרת הדוח")
    args = parser.parse_args()

    if args.cmd == "build":
        rows = build_kit(args.out, args.seed)
        print(f"\nנוצרו {len(rows)} מבחנים בתיקייה {args.out}. "
              f"עכשיו מעלים כל קובץ לסוכן עם השאלה מ-responses.csv, ומדביקים את התשובה בעמודה response.")
    else:
        summary = score_kit(args.kit, args.responses, args.target)
        print(summary["report"])


if __name__ == "__main__":
    main()
