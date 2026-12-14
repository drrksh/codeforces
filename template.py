"""
Problem:    https://codeforces.com/contest/<contestId>/problem/<index>
Difficulty: <rating>        Tags: <tags>

Key idea:
  <two or three lines: what observation cracks it, and why it is correct>

Complexity: O(<time>) time, O(<space>) space
"""
import sys

input = sys.stdin.readline  # much faster than the built-in input()


def solve():
    n = int(input())
    a = list(map(int, input().split()))



def main():
    t = int(input())  # remove if the problem has a single test case
    out = []
    for _ in range(t):
        out.append(str(solve()))
    print("\n".join(out))


main()
