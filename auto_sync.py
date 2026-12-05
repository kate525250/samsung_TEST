"""대시보드 관련 파일이 바뀌면 GitHub(kate525250/samsung_TEST)에 자동 반영한다.

작업 스케줄러가 5분마다 pythonw.exe 로 실행한다 (창이 뜨지 않음).
바뀐 파일이 없으면 아무것도 하지 않는다. 결과는 auto_sync.log 에 남긴다.

수동 실행:  python auto_sync.py
"""

import datetime
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent
LOG = REPO / "auto_sync.log"

# 올릴 대상 (새로 생긴 파일 · 삭제된 파일 포함). 엑셀 잠금파일 ~$ 는 .gitignore 로 제외된다.
PATHSPECS = [
    "app.py",
    "requirements.txt",
    "대시보드_기획서.md",
    "삼성닷컴/삼성닷컴Product_DB*.xlsx",
    "변경사항/변경사항.xlsx",
    "*/수집/*_data_*.xlsx",
]

NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0


def git(*args):
    return subprocess.run(
        ["git", *args], cwd=REPO, capture_output=True, text=True,
        encoding="utf-8", errors="replace", creationflags=NO_WINDOW,
    )


def log(msg):
    stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(f"[{stamp}] {msg}\n")
    print(msg)


def main():
    for spec in PATHSPECS:              # 하나씩 add: 일치하는 파일이 없는 패턴이 있어도 나머지는 진행
        git("add", "-A", "--", spec)

    changed = git("diff", "--cached", "--name-only").stdout.split()
    if not changed:
        print("변경 없음")
        return

    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    body = "\n".join(f"- {p}" for p in changed)
    r = git("commit", "-m", f"자동 동기화: 파일 {len(changed)}개 ({now})", "-m", body)
    if r.returncode != 0:
        log(f"커밋 실패: {r.stderr.strip() or r.stdout.strip()}")
        return

    # 원격에 다른 커밋이 있으면 먼저 받아서 위에 얹는다
    r = git("pull", "--rebase", "--autostash", "origin", "main")
    if r.returncode != 0:
        git("rebase", "--abort")
        log(f"pull 실패 (원격과 충돌) — 수동 확인 필요: {r.stderr.strip()}")
        return

    r = git("push", "origin", "main")
    if r.returncode != 0:
        log(f"push 실패: {r.stderr.strip()}")
        return
    log(f"반영 완료 ({len(changed)}개): {', '.join(changed)}")


if __name__ == "__main__":
    main()
