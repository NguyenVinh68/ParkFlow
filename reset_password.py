"""Đặt lại mật khẩu ParkFlow ngay trên máy chạy ứng dụng (khi quên mật khẩu).

Chỉ người có quyền truy cập thư mục data mới chạy được, nên đây là cách khôi phục
ngoại tuyến hợp lý cho một ứng dụng nội bộ. Công cụ:
  * sao lưu cơ sở dữ liệu trước khi ghi,
  * dùng đúng hàm băm PBKDF2 của backend với salt mới,
  * tăng `version` để mọi phiên đăng nhập cũ của tài khoản đó hết hiệu lực.

Cách dùng:  .\\.venv\\Scripts\\python.exe reset_password.py
"""
import getpass
import secrets
import shutil
import sqlite3
import sys
import time

from parkflow.backend import DB, password_hash


def main():
    # Windows consoles may default to a legacy code page without Vietnamese marks.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    if not DB.is_file():
        print("Không tìm thấy cơ sở dữ liệu:", DB)
        return 1
    with sqlite3.connect(DB) as cx:
        users = cx.execute("SELECT login, role, enabled FROM users ORDER BY id").fetchall()
    print("Tài khoản hiện có:")
    for login, role, enabled in users:
        print(f"  - {login} ({role}{'' if enabled else ', đang khóa'})")
    login = input("Tên đăng nhập cần đặt lại: ").strip()
    if not any(login.lower() == u[0].lower() for u in users):
        print("Không có tài khoản này.")
        return 1
    password = getpass.getpass("Mật khẩu mới (ít nhất 10 ký tự, không hiện khi gõ): ")
    if len(password) < 10:
        print("Mật khẩu cần ít nhất 10 ký tự.")
        return 1
    if getpass.getpass("Nhập lại mật khẩu mới: ") != password:
        print("Hai mật khẩu chưa khớp. Chưa thay đổi gì.")
        return 1
    backup = DB.with_name(f"{DB.stem}.backup-{time.strftime('%Y%m%d-%H%M%S')}{DB.suffix}")
    shutil.copy2(DB, backup)
    salt = secrets.token_hex(16)
    with sqlite3.connect(DB) as cx:
        cx.execute("UPDATE users SET hash=?, enabled=1, version=version+1 WHERE login=? COLLATE NOCASE",
                   (salt + ":" + password_hash(password, salt), login))
    print(f"Đã đặt lại mật khẩu cho '{login}' và mở khóa tài khoản.")
    print("Các phiên đăng nhập cũ đã hết hiệu lực. Bản sao lưu:", backup.name)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (KeyboardInterrupt, EOFError):
        print("\nĐã hủy, chưa thay đổi gì.")
        sys.exit(1)
