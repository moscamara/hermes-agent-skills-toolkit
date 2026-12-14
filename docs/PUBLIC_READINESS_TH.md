# ผลตรวจความพร้อมก่อนเผยแพร่ — v0.1.3

วันที่ตรวจ: 14 ธันวาคม 2026

## สถานะ

รอบนี้เป็น deep security review ต่อจาก v0.1.2 และแก้ทั้งตัว CLI, การอ่านไฟล์, ตัวตรวจแพ็กเกจ และระบบ CI เป้าหมายคือเปิดเผยซอร์สในฐานะ **development preview ที่ระบุข้อจำกัดตามจริง**

ชุดแก้ล่าสุดผ่านทั้งการทดสอบในเครื่องและ CI จริงครบทั้ง 7 ชุดแล้ว จากผลที่ตรวจ **ไม่พบประเด็นค้างที่ขวางการเปิด Public ในฐานะ development preview ภายใต้ขอบเขตที่ระบุ** ผลนี้ไม่ใช่การรับรองว่าปลอดภัยทุกกรณี และ repository ยังเป็น Private ณ เวลาตรวจ

หลักฐาน implementation คือ commit [1d2b2246](https://github.com/moscamara/hermes-agent-skills-toolkit/commit/1d2b2246f021deefaef10bcc498a83caaed701f9) และ [CI run 49295953298](https://github.com/moscamara/hermes-agent-skills-toolkit/actions/runs/49295953298) ซึ่งอ่าน log ครบทุก job แล้ว การอัปเดตรายงานฉบับนี้เป็นการแก้เอกสารเท่านั้น ไม่เปลี่ยนโค้ด Python, tests, dependency locks หรือ workflow

## ปัญหาที่แก้

| ประเด็น | สิ่งที่เปลี่ยน |
|---|---|
| สลับโฟลเดอร์เป็น symlink ระหว่างตรวจ | ระบบ POSIX ที่รองรับอ่านผ่าน directory descriptors พร้อมตรวจ identity; ระบบอื่นตรวจซ้ำแบบ portable และปฏิเสธเมื่อพบความเปลี่ยนแปลงที่ตรวจจับได้ |
| JSON ขนาดเล็กขยายเป็น object จำนวนมาก | ตรวจโครงสร้างก่อน parse; payload 3.95 MB เดิมใช้ peak RSS ประมาณ 163.5 MiB ในกรณีที่ปฏิเสธได้ตามปกติ รุ่นใหม่ประมาณ 20.4 MiB ในการทดลองเดียวกัน |
| สร้าง manifest ใหญ่เกินกว่าที่อ่านกลับได้ | ตรวจขนาดของ bytes ที่จะเขียนจริง รวม newline; เกินขอบเขตแล้วไม่ส่ง manifest ออก stdout |
| ตัวอักษรควบคุมที่ซ่อนใน YAML escapes | ตรวจค่าหลัง decode รวม key และ collection ที่ซ้อนกัน |
| Secret ปรากฏใน error ของ CLI arguments | ใช้ข้อความผิดพลาดทั่วไป ไม่สะท้อนค่าที่รับมา |
| ชื่อไฟล์กำกวมหรือชนกันข้ามระบบ | บังคับ SKILL.md ตรงตัว ตรวจ reserved names, trailing dot/space และการชนกันจาก case/Unicode |
| Windows รายงานเวลาไฟล์ต่างกันระหว่าง stat กับ fstat | เปรียบเทียบ identity และ metadata ที่มีความหมายตรงกันระหว่าง API พร้อมรักษาการตรวจ metadata เต็มชุดภายใน API เดียวกัน; ยืนยันด้วย Windows จริง |
| แพ็กเกจมีไฟล์หรือ dependency ส่วนเกิน | ตรวจรายการและ bytes เทียบ source, metadata, entry point, dependency graph และ RECORD ก่อนติดตั้ง |
| ชื่อดิบใน ZIP ถูก parser ปรับก่อนตรวจ | ตรวจ raw name และ encoding ก่อน normalize หรือ truncate ที่ NUL ทำให้ชื่อที่ผิดกฎไม่เลี่ยงการตรวจบน Windows |
| ZIP/TAR ใช้หน่วยความจำก่อนตรวจ limit | ตรวจ central directory/PAX ล่วงหน้าและคลาย gzip เป็นช่วงที่จำกัดขนาด |
| Pin version โดยไม่ตรวจ artifact | เพิ่ม SHA-256 locks, binary-only download, offline build/install และ installer รุ่นที่ตรวจไว้ |
| ตัวตรวจ secrets อ่านคนละชุดกับไฟล์ที่จะ commit | ตรวจ bytes กับ Git index ก่อน scan; ไม่ยอมผ่านเมื่อ working tree กับ staged content ต่างกัน |
| ตัวตรวจเอง import หรือเรียกเครื่องมือผิดที่ | ใช้ isolated Python, โหลดเฉพาะ helper ที่รีวิว และหา Git ด้วย absolute path ที่อยู่นอก candidate |
| subprocess ใช้ output/process เกินขอบเขต | จำกัด output ขณะเกิดขึ้น, ทำงาน serial, timeout และเก็บกวาด process/pipe ที่เกี่ยวข้อง |

## หลักฐานที่มี

มี **140 test methods ที่แตกต่างกัน** ทดสอบซ้ำใน 7 สภาพแวดล้อม รวมผ่าน 964 executions และข้ามตามข้อจำกัดของ platform 16 executions ไม่มี test ล้มเหลว

| สภาพแวดล้อม | Python ที่รันจริง | ผ่าน / ข้าม |
|---|---|---|
| Ubuntu 5 ชุด | 3.11.18, 3.12.16, 3.13.18, 3.14.10, 3.15.2 | แต่ละชุด 139 / 1 |
| macOS 15.8.3 ARM64 | 3.15.2 | 137 / 3 |
| Windows x64 | 3.15.2 | 132 / 8 |

รายการที่ข้ามเกี่ยวกับ API เฉพาะระบบ เช่น Windows Job Objects บน Linux, Linux descriptor accounting บนระบบอื่น, FIFO/POSIX descriptor traversal บน Windows และ fixture ชื่อไฟล์ต่าง case บน filesystem ที่มองเป็นชื่อเดียวกัน รายชื่อและเหตุผลครบถ้วนอยู่ใน TEST_REPORT.md ไม่ได้นับรายการที่ข้ามว่าผ่าน

ทุก job ผ่าน offline build, ตรวจ wheel/sdist, ติดตั้ง wheel ทดสอบนอก checkout และตรวจตัวอย่าง skill ทั้ง 3 แบบ strict โดยไม่ได้รันเนื้อหา การทดสอบ cleanup ของ Windows Job Objects และ subprocess ผ่านบน Windows จริง นอกจากนี้ CI รอบก่อนหน้าผ่าน macOS 26.7.3 ARM64 ด้วยโค้ด Python และ tests ชุดเดียวกันแล้ว

Source gate ตรวจไฟล์ปัจจุบันทั้ง 35 ไฟล์กับ Git index ก่อน scan: ไม่พบ secret ที่ detectors ตรวจจับได้ โดยไม่ส่ง credential ไปลองกับ provider และไม่ให้ inline allowlist ซ่อนผล

ประวัติที่ตรวจครอบคลุม 9 commits ที่เก็บไว้, 7 trees และ 49 file blobs ซึ่งตรวจ Git object hash ก่อน scan รวมถึงข้อความ commit, paths, refs และ metadata ผู้เขียน ใช้ 27 detectors โดยไม่ตรวจ credential กับ provider และไม่ยอมให้ inline allowlist ซ่อนผล: ไม่พบ findings ในขอบเขตนี้ ไม่ใช่การรับรองว่าเข้าถึง dangling/deleted objects ทุกตัวได้

Dependency audit ตรวจ runtime PyYAML 6.0.4 และรายการ tooling ที่ lock ไว้ 35 packages ไม่พบช่องโหว่ที่มีรายงานในเวลาที่ตรวจ และไม่มี packages ที่ถูกข้าม จำนวนสองกลุ่มนี้มีส่วนซ้ำกัน

Bandit 1.9.4 รายงาน 12 findings: High 0, Medium 1 และ Low 11 ตรวจเหตุผลครบทุกจุดแล้วและไม่เหลือประเด็นค้างในขอบเขตนี้ โดย Medium เป็นการเรียก custom loader ที่สืบทอดจาก SafeLoader ส่วน Low เกี่ยวกับ subprocess ที่ควบคุม argument และข้อมูลสุ่มจำลองใน tests ไม่มีการปิดกฎเพื่อให้ผลดูสะอาด และ raw exit code ของ Bandit ยังเป็น 1 จึงไม่อ้างว่า scanner รายงานศูนย์ findings

รายละเอียดผลทดสอบและผล CI ที่ยืนยันแล้วให้อ้างอิง [TEST_REPORT.md](TEST_REPORT.md) เป็นหลัก ส่วนขอบเขต finding และวิธีวัดอยู่ใน [SECURITY_REVIEW.md](SECURITY_REVIEW.md)

## ข้อจำกัดที่ยังต้องรักษา

ต้องตรวจโฟลเดอร์ที่แยกเตรียมไว้และไม่มีโปรเซสอื่นแก้ไขพร้อมกัน แม้ POSIX จะป้องกัน active path swaps ได้ดีขึ้น แต่ยังไม่ใช่ atomic snapshot และอาจไม่เห็นการแก้ไข subtree ที่ตรวจเสร็จไปแล้ว Windows ไม่ได้มี atomic guarantees เท่ากับ POSIX backend

เครื่องมือนี้ไม่ได้ตรวจพบ secret ทุกชนิด, personal information ทุกแบบ, malware หรือ prompt injection และไม่ได้อนุมัติให้รัน skill ที่ผ่านการตรวจ Hash ยืนยันการเปลี่ยน bytes เมื่อเทียบกับ baseline ที่เชื่อถือได้ ไม่ยืนยันเจ้าของหรือความปลอดภัยของเนื้อหา

การตรวจนี้ใช้ AI-assisted maintainer review ไม่ใช่ independent human audit, penetration test หรือ Codex Security Cloud scan ยังไม่มีผลทดสอบโหลดและรันจริงใน Hermes/Codex รุ่นที่ระบุ และไม่อ้างว่ามีผู้ใช้ภายนอกหรือ production certification

## การดูแลต่อ

ใช้ Python 3.11 ขึ้นไป, ทำตามขั้นตอน hash-locked installation ใน README, รักษา CI และ scheduled advisory checks และเปิด private vulnerability reporting เมื่อเปลี่ยนเป็น Public โดยใช้แนวทางใน SECURITY.md

การเปิดซอร์สหรือผลตรวจผ่านไม่ได้รับประกันการคัดเลือกเข้าโครงการสนับสนุน open source การสมัครควรอ้างบทบาท maintainer, การใช้งาน และผลกระทบที่มีหลักฐานจริง
