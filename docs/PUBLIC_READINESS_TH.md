# ความพร้อมด้านความปลอดภัยและการเผยแพร่ — v0.1.4

วันที่ตรวจ: 15 ธันวาคม 2026 (Australia/Adelaide)

## สถานะและขอบเขต

รอบนี้ต่อจาก commit `5f4273ad` โดยแก้การส่งต่อ credentials ในเครื่องมือ maintainer และตรวจข้อมูลที่จะมองเห็นเมื่อเผยแพร่บน GitHub เพิ่มเติม เป้าหมายคือ development preview ที่ระบุขอบเขตตามจริง ไม่ใช่การรับรองความปลอดภัย 100% ของบัญชี เครื่อง หรือ API keys ทุกแห่ง

ตัว repository ยังเป็น Private การตั้งค่าบัญชีและ branch protection เป็นงานแยกจากโค้ด จึงไม่ใช้ผลทดสอบผ่านแทนหลักฐานว่าเปิดมาตรการเหล่านั้นแล้ว

## การแก้ใน v0.1.4

| ประเด็น | การแก้ |
|---|---|
| Key ใน environment หลุดไปยังโปรแกรมลูก | สร้าง environment ใหม่โดยไม่คัดลอกตัวแปรจากผู้เรียก รวมชื่อ key ที่ยังไม่รู้จัก proxy credentials และ agent sockets |
| โปรแกรมอ่าน configuration/credentials จาก home เดิม | สร้าง home, config, cache, temp และ netrc ใหม่สำหรับแต่ละงาน ปิดหรือชี้ Git/pip configuration ไปที่พื้นที่ว่าง |
| คำสั่งเริ่มต้นโหลด dependency ก่อนล้าง environment | ใช้ตัวเรียกงานจาก standard library ด้วย `python -I -S` แล้วจึงเริ่ม pip, verifier, tests และ audit ใน environment ใหม่ |
| PATH หรือค่าตำแหน่งโฟลเดอร์ถูกเปลี่ยน | ใช้ตำแหน่ง Git ของระบบและ native Windows folder APIs โดยไม่เชื่อค่าที่ส่งมาจาก environment |
| Venv/ensurepip และ snapshot ยังรับค่าของเครื่องเดิม | ย้าย bootstrap ไปทำในโปรแกรมลูกที่ล้าง environment แล้ว และสร้างพื้นที่ทำงานจากตำแหน่ง OS ที่กำหนดไว้ |
| Error สะท้อน arguments, path หรือ output ภายใน | ใช้ข้อความผิดพลาดทั่วไป จำกัด output/เวลาของโปรแกรมลูก และรายงานเฉพาะผลที่ผ่านการตรวจรูปแบบ |

คำสั่ง maintainer รับเฉพาะชื่องานที่กำหนด ไม่มีช่องให้ส่ง shell command, executable, module หรือ arguments เพิ่มตามอำเภอใจ ขั้นตอนติดตั้งและ CI ใช้ตัวเรียกงานชุดเดียวกัน ดูคำสั่งใน README และ CONTRIBUTING

## ผลทดสอบ

ตัวเรียกงานฉบับใหม่ผ่าน 160 test methods บน Linux: ผ่าน 159 และข้าม 1 กรณี Windows Job Objects ที่ต้องใช้ Windows จริง การตรวจ skill ตัวอย่างรายงาน 3 skills / 3 files / zero findings ผล native CI ของ revision นี้ยังรอการรันจริงครบทั้ง 7 ชุด โดยจะบันทึกตามหลักฐานใน [TEST_REPORT.md](TEST_REPORT.md)

Bandit 1.9.4 ตรวจ Python ทั้ง 14 ไฟล์ พบ 14 findings: High 0, Medium 2 และ Low 12 ตรวจรายจุดแล้วไม่เหลือประเด็นที่ยังอธิบายไม่ได้ในขอบเขตนี้ Medium เกี่ยวกับ SafeLoader subclass และการใช้ /tmp เป็น parent ของ temporary directories ที่สร้างชื่อใหม่อย่างปลอดภัย Raw exit code ยังเป็น 1 ไม่มีการปิดกฎเพื่อให้ผลดูสะอาด

## การตรวจข้อมูลที่จะเผยแพร่

ตรวจ snapshot ที่ commit `5f4273ad` ครอบคลุม 18 Actions runs, 77 jobs และ logs ที่มีให้ดาวน์โหลด 76 ชุด รวมถึง 15 commits, 13 trees, file blobs ที่ตรวจ hash แล้ว 98 ตัว, PRs 2 รายการ และ conversation comments 2 รายการ ไม่พบ artifacts, releases หรือ tag refs ที่ต้องดาวน์โหลดเพิ่มเติม

เครื่องมือ 27 detectors ตรวจข้อมูล 299 ชุด รวม 6,129,502 bytes พบ high-entropy hexadecimal 967 occurrences ซึ่งตรวจที่มาเป็นรายจุดแล้วว่าทั้งหมดเป็น Git object identifiers 171 ค่าที่มีหลักฐานยืนยัน **ไม่มี finding ที่ยังอธิบายไม่ได้ และไม่พบ credential จริงในขอบเขตนี้** ไม่ได้ปิด detector หรือใส่ allowlist เพื่อให้ผลดูสะอาด

Log ที่ไม่มีมีเพียง job ที่ถูกยกเลิกก่อนรันและมีศูนย์ขั้นตอน ตรวจสอบรายละเอียดและข้อจำกัดได้ใน [PUBLICATION_EXPOSURE.md](PUBLICATION_EXPOSURE.md) ผลนี้ไม่ครอบคลุมข้อมูลที่ถูกลบ ไม่ถูกแสดง หมดอายุ หรือถูก GitHub ปิดบังไว้

## สิทธิ์และการตั้งค่าที่ตรวจได้

- Connector รายงานการเข้าถึงแบบเลือก repository และรายการที่เข้าถึงได้มีโปรเจกต์นี้เพียงแห่งเดียว
- Workflow ขอสิทธิ์อ่าน repository และไม่อ้างอิง API secrets ของผู้ใช้
- GitHub รายงานว่า `main` ยังไม่มี branch protection และไม่บังคับ required status checks
- Ruleset ของ private repository ติดข้อจำกัดแพลนตามข้อความตอบกลับของ GitHub ไม่ได้เปลี่ยนแพลนหรือเปิด Public เพื่อข้ามข้อจำกัด
- การตรวจ 2FA/passkey, sessions และ settings ที่ต้องใช้หน้าเว็บยังไม่เสร็จ เพราะ browser สำหรับตั้งค่าบัญชีอยู่ที่หน้า sign-in
- ไม่ได้อ่าน ทดสอบ หรือหมุนเวียน API key จริง จึงยังไม่ยืนยันสิทธิ์และวงเงินของ key ที่ผู้ให้บริการภายนอก

รายการตั้งค่าที่เตรียมไว้มี branch rule สำหรับ main, ชื่อ required checks ทั้ง 7 ชุดพร้อม GitHub Actions integration ID ที่อ่านจาก API, default token แบบ read-only และการจำกัดการรัน workflow จากผู้ร่วมงานภายนอก อยู่ใน [CREDENTIAL_SECURITY.md](CREDENTIAL_SECURITY.md) รายการที่ยังไม่บังคับใช้ไม่ได้ถูกอ้างว่าเปิดแล้ว

## ข้อจำกัดที่ต้องรักษา

การล้าง environment ไม่ได้ตัดสิทธิ์โปรเซสในการอ่านไฟล์ของบัญชีเดียวกัน ไม่ได้แยก keychain, network หรือ kernel และไม่ป้องกัน interpreter ที่ถูกแก้ไข ควรใช้บัญชีหรือ runner แยกที่ไม่มี key/ไฟล์ production เมื่อรัน build หรือ tests

การตรวจ skill ต้องทำกับชุดไฟล์ที่แยกเตรียมไว้และไม่มีโปรเซสอื่นแก้ไขพร้อมกัน เครื่องมือยังไม่ใช่ malware detector หรือระบบอนุมัติให้รัน skill ที่ผ่านผลตรวจ Hash ยืนยัน bytes เทียบกับ baseline ที่เชื่อถือได้ ไม่ยืนยันเจ้าของหรือความปลอดภัยของเนื้อหา

ไม่มีการอ้าง independent human audit, penetration test, Codex Security Cloud scan หรือการทดสอบรันจริงใน Hermes/Codex รุ่นที่ระบุ การเปิดซอร์สหรือผลตรวจผ่านไม่รับประกันการคัดเลือกเข้าโครงการสนับสนุน open source
