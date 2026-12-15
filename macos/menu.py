"""Thai macOS launcher for the verified portable package, with no shell evaluation."""
from datetime import datetime
from pathlib import Path
import shlex
import sys


def _input_path(prompt):
    raw = input(prompt).strip()
    if not raw:
        raise ValueError
    path = Path(raw).expanduser()
    if not path.exists():
        # Terminal escapes spaces and quotes for Finder drops. Tokenize one
        # path only. Never interpret shell variables or evaluate input.
        parts = shlex.split(raw)
        if len(parts) != 1 or not parts[0]:
            raise ValueError
        path = Path(parts[0]).expanduser()
    if not path.exists():
        raise ValueError
    return str(path.absolute())


def run(main, destination):
    from skillguard import __version__
    from skillguard.metadata import PROFILES

    print(f'\nSkillGuard {__version__}  ·  ตรวจในเครื่องโดยไม่รันโค้ดใน Skill\n'
          '  1   ตรวจโฟลเดอร์ Skill หรือไฟล์ .zip / .skill\n'
          '  2   ตรวจตำแหน่งติดตั้ง Skill ที่รู้จักในบัญชีนี้\n'
          '  3   บันทึก baseline จากชุดไฟล์ที่ตรวจทานแล้ว\n'
          '  4   เปรียบเทียบกับ baseline เดิม\n'
          '  0   ออก\n')
    try:
        choice = input('เลือกหมายเลขแล้วกด Return > ').strip()
        if choice == '0':
            return 0
        if choice not in {'1', '2', '3', '4'}:
            raise ValueError
        root = '--installed' if choice == '2' else _input_path('ลากโฟลเดอร์หรือไฟล์เข้ามา แล้วกด Return > ')
        default = 'auto' if choice == '2' else 'generic'
        profile = input(f'โปรไฟล์ {", ".join(PROFILES)} (กด Return เพื่อใช้ {default}) > ').strip().casefold()
        if profile and profile not in PROFILES and profile != default:
            raise ValueError
        flags = ['--profile', profile] if profile and profile != default else []
        stamp = datetime.now().strftime('%Y%m%d-%H%M%S-%f')
        target = destination / f'SkillGuard-{stamp}.html'
        if choice == '3':
            if input('หากตรวจทานและเชื่อถือไฟล์ต้นฉบับแล้ว พิมพ์ YES เพื่อบันทึก > ').strip() != 'YES':
                print('ยกเลิกแล้ว')
                return 0
            target = target.with_suffix('.json')
            args = ['baseline', 'create', root, str(target), *flags]
        else:
            if choice == '4':
                baseline = _input_path('ลากไฟล์ baseline .json เดิม แล้วกด Return > ')
                args = ['baseline', 'verify', root, baseline]
            else:
                args = ['scan', root]
            args += [*flags, '--format', 'html', '--output', str(target)]
        print('กำลังตรวจ…', flush=True)
        status = main(args)
        if status != 2 and (choice != '3' or status == 0):
            print(f'\nบันทึก {target.name} ไว้ข้างตัวโปรแกรมแล้ว')
            if choice != '3':
                print('เปิดไฟล์ HTML ใน Chrome และคลิกหัวข้อเพื่อดูตำแหน่งที่พบ\n'
                      'PASS = ไม่พบปัญหาตามกฎที่ตรวจ   REVIEW = ควรทบทวน\n'
                      'BLOCKED = มีข้อผิดพลาดหรือจุดเสี่ยง   CHANGED = ไฟล์เปลี่ยนจาก baseline')
            else:
                print('แยกเก็บไฟล์นี้ไว้ในที่ปลอดภัย เพื่อใช้เปรียบเทียบภายหลัง')
        else:
            print('ไม่ได้บันทึกไฟล์ โปรดตรวจข้อความด้านบนและเลือกตำแหน่งที่อ่านและเขียนได้')
        return status
    except (KeyboardInterrupt, EOFError):
        print('\nยกเลิกแล้ว')
        return 0
    except (ValueError, OSError, RuntimeError):
        print('ข้อมูลไม่ถูกต้อง ให้เลือกหนึ่งตำแหน่งที่มีอยู่จริงและใช้ชื่อโปรไฟล์ในรายการ')
        return 2


if __name__ == '__main__':
    if not sys.flags.isolated or not sys.flags.no_site or sys.version_info < (3, 11):
        raise SystemExit('Use SkillGuard.command with Python 3.11 or later.')
    folder = Path(__file__).resolve().parent
    app = folder / 'skillguard.pyz'
    if app.is_symlink() or not app.is_file():
        raise SystemExit('Place the verified skillguard.pyz beside SkillGuard.command.')
    sys.path.insert(0, str(app))
    from skillguard.__main__ import main
    raise SystemExit(run(main, folder))
