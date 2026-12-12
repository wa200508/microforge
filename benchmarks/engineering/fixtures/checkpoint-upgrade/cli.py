import argparse
import json

from checkpoint import load, mark


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("path")
    parser.add_argument("--mark")
    args = parser.parse_args()
    completed = load(args.path)["completed"] if args.mark is None else mark(args.path, args.mark)
    print(json.dumps(completed))


if __name__ == "__main__":
    main()
