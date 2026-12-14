# ผลตรวจความพร้อมก่อนเผยแพร่ — v0.1.3

วันที่ตรวจ: 14 ธันวาคม 2026

## สถานะ

รอบนี้เป็น deep security review ต่อจาก v0.1.2 และแก้ทั้งตัว CLI, การอ่านไฟล์, ตัวตรวจแพ็กเกจ และระบบ CI เป้าหมายคือเปิดเผยซอร์สในฐานะ **development preview ที่ระบุข้อจำกัดตามจริง**

ชุดแก้ล่าสุดผ่านการทดสอบในเครื่องแล้ว รอบ CI ก่อนหน้าผ่าน Linux ทั้ง 5 รุ่น และยืนยันการแก้ metadata กับการ build/install บน Windows แล้ว จากนั้นแก้เพิ่มเรื่องชื่อดิบใน ZIP และ test fixture ที่แปลง newline จึงยังรอผล CI รอบใหม่ให้ครบทั้ง 7 ชุด ไม่ถือว่าการเพิ่ม workflow เท่ากับการทดสอบผ่าน และยังไม่ได้เปลี่ยน repository เป็น Public

## ปัญหาที่แก้

| ประเด็น | สิ่งที่เปลี่ยน |
|---|---|
| สลับโฟลเดอร์เป็น symlink ระหว่างตรวจ | ระบบ POSIX ที่รองรับอ่านผ่าน directory descriptors พร้อมตรวจ identity; ระบบอื่นตรวจซ้ำแบบ portable และปฏิเสธเมื่อพบความเปลี่ยนแปลงที่ตรวจจับได้ |
| JSON ขนาดเล็กขยายเป็น object จำนวนมาก | ตรวจโครงสร้างก่อน parse; payload 3.95 MB เดิมใช้ peak RSS ประมาณ 163.5 MiB ในกรณีที่ปฏิเสธได้ตามปกติ รุ่นใหม่ประมาณ 20.4 MiB ในการทดลองเดียวกัน |
| สร้าง manifest ใหญ่เกินกว่าที่อ่านกลับได้ | ตรวจขนาดของ bytes ที่จะเขียนจริง รวม newline; เกินขอบเขตแล้วไม่ส่ง manifest ออก stdout |
| ตัวอักษรควบคุมที่ซ่อนใน YAML escapes | ตรวจค่าหลัง decode รวม key และ collection ที่ซ้อนกัน |
| Secret ปรากฏใน error ของ CLI arguments | ใช้ข้อความผิดพลาดทั่วไป ไม่สะท้อนค่าที่รับมา |
| ชื่อไฟล์กำกวมหรือชนกันข้ามระบบ | บังคับ SKILL.md ตรงตัว ตรวจ reserved names, trailing dot/space และการชนกันจาก case/Unicode |
| แพ็กเกจมีไฟล์หรือ dependency ส่วนเกิน | ตรวจรายการและ bytes เทียบ source, metadata, entry point, dependency graph และ RECORD ก่อนติดตั้ง |
| ชื่อดิบใน ZIP ถูก parser ปรับก่อนตรวจ | ตรวจ raw name และ encoding ก่อน normalize หรือ truncate ที่ NUL ทำให้ชื่อที่ผิดกฎไม่เลี่ยงการตรวจบน Windows |
| ZIP/TAR ใช้หน่วยความจำก่อนตรวจ limit | ตรวจ central directory/PAX ล่วงหน้าและคลาย gzip เป็นช่วงที่จำกัดขนาด |
| Pin version โดยไม่ตรวจ artifact | เพิ่ม SHA-256 locks, binary-only download, offline build/install และ installer รุ่นที่ตรวจไว้ |
| ตัวตรวจ secrets อ่านคนละชุดกับไฟล์ที่จะ commit | ตรวจ bytes กับ Git index ก่อน scan; ไม่ยอมผ่านเมื่อ working tree กับ staged content ต่างกัน |
| ตัวตรวจเอง import หรือเรียกเครื่องมือผิดที่ | ใช้ isolated Python, โหลดเฉพาะ helper ที่รีวิว และหา Git ด้วย absolute path ที่อยู่นอก candidate |
| subprocess ใช้ output/process เกินขอบเขต | จำกัด output ขณะเกิดขึ้น, ทำงาน serial, timeout และเก็บกวาด process/pipe ที่เกี่ยวข้อง |

## หลักฐานที่มี

การทดสอบล่าสุดมี 140 test methods: บน Linux ผ่าน 139 และข้าม 1 ที่ใช้เฉพาะ Windows ตัวอย่าง skill ทั้ง 3 ผ่าน strict scan โดยไม่ได้รันเนื้อหา

ประวัติที่ตรวจครอบคลุม 9 commits ที่เก็บไว้, 7 trees และ 49 file blobs ซึ่งตรวจ Git object hash ก่อน scan รวมถึงข้อความ commit, paths, refs และ metadata ผู้เขียน ใช้ 27 detectors โดยไม่ตรวจ credential กับ provider และไม่ยอมให้ inline allowlist ซ่อนผล: ไม่พบ findings ในขอบเขตนี้ ไม่ใช่การรับรองว่าเข้าถึง dangling/deleted objects ทุกตัวได้

Dependency audit ตรวจ runtime PyYAML 6.0.4 และรายการ tooling ที่ lock ไว้ 35 packages ไม่พบช่องโหว่ที่มีรายงานในเวลาที่ตรวจ และไม่มี packages ที่ถูกข้าม จำนวนสองกลุ่มนี้มีส่วนซ้ำกัน

รายละเอียดผลทดสอบและผล CI ที่ยืนยันแล้วให้อ้างอิง [TEST_REPORT.md](TEST_REPORT.md) เป็นหลัก ส่วนขอบเขต finding และวิธีวัดอยู่ใน [SECURITY_REVIEW.md](SECURITY_REVIEW.md)

## ข้อจำกัดที่ยังต้องรักษา

ต้องตรวจโฟลเดอร์ที่แยกเตรียมไว้และไม่มีโปรเซสอื่นแก้ไขพร้อมกัน แม้ POSIX จะป้องกัน active path swaps ได้ดีขึ้น แต่ยังไม่ใช่ atomic snapshot และอาจไม่เห็นการแก้ไข subtree ที่ตรวจเสร็จไปแล้ว Windows ไม่ได้มี atomic guarantees เท่ากับ POSIX backend

เครื่องมือนี้ไม่ได้ตรวจพบ secret ทุกชนิด, personal information ทุกแบบ, malware หรือ prompt injection และไม่ได้อนุมัติให้รัน skill ที่ผ่านการตรวจ Hash ยืนยันการเปลี่ยน bytes เมื่อเทียบกับ baseline ที่เชื่อถือได้ ไม่ยืนยันเจ้าของหรือความปลอดภัยของเนื้อหา

การตรวจนี้ใช้ AI-assisted maintainer review ไม่ใช่ independent human audit, penetration test หรือ Codex Security Cloud scan ยังไม่มีผลทดสอบโหลดและรันจริงใน Hermes/Codex รุ่นที่ระบุ และไม่อ้างว่ามีผู้ใช้ภายนอกหรือ production certification

## การดูแลต่อ

ใช้ Python 3.11 ขึ้นไป, ทำตามขั้นตอน hash-locked installation ใน README, รักษา CI และ scheduled advisory checks และเปิด private vulnerability reporting เมื่อเปลี่ยนเป็น Public โดยใช้แนวทางใน SECURITY.md

การเปิดซอร์สหรือผลตรวจผ่านไม่ได้รับประกันการคัดเลือกเข้าโครงการสนับสนุน open source การสมัครควรอ้างบทบาท maintainer, การใช้งาน และผลกระทบที่มีหลักฐานจริง
