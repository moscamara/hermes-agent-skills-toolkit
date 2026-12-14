# รายงานความพร้อมเผยแพร่ — Hermes Agent Skills Toolkit v0.1.2

วันที่ตรวจ: 14 ธันวาคม 2026  
Repository: https://github.com/moscamara/hermes-agent-skills-toolkit

## ข้อสรุป

**พร้อมเผยแพร่เป็นโครงการ open source ระยะ development preview ตามขอบเขตที่ระบุใน README** หลังแก้ข้อบกพร่องที่ยืนยันได้และผ่าน CI ครบ 5 ชุด ไม่พบประเด็นที่ยังเป็นตัวขัดขวางการเผยแพร่ภายในขอบเขตการตรวจนี้

รายงานนี้ประเมินความพร้อมของโค้ด การเปลี่ยนสถานะ repository เป็น Public และการสร้าง release เป็นการดำเนินการแยกต่างหาก โปรเจกต์ยังไม่ได้รับการรับรองด้านความปลอดภัย และไม่ได้อ้างว่าผ่านการทดสอบใช้งานจริงกับ Hermes/Codex

## ปัญหาที่พบและแก้แล้ว

| ประเด็น | ผลกระทบ | การแก้ไข |
|---|---|---|
| YAML ที่ใช้ explicit tag ผิดรูปแบบ | โปรแกรมหยุดพร้อม traceback และอาจเปิดเผยค่าที่ดูเหมือน secret | ตรวจชนิด mapping และแปลง parser exception เป็นข้อความทั่วไป ตรวจไฟล์อื่นต่อได้ |
| Token ในชื่อไฟล์ที่มี prefix เช่น underscore | อาจหลุดผ่านการตรวจและถูกพิมพ์ใน manifest | ปรับรูปแบบการตรวจและปกปิด path ทดสอบทั้ง check, manifest และ verify |
| การแก้ pattern กว้างเกินไป | ชื่อไฟล์ทั่วไปที่ขึ้นด้วย task-/risk- ถูกจับผิด | ปรับขอบเขต pattern พร้อมเพิ่ม regression test สำหรับชื่อไฟล์ปกติ |
| Hard link บน Windows | ปฏิเสธไฟล์ได้ แต่ชนิดข้อผิดพลาดผิดจน CI ล้มเหลว | คงการปฏิเสธไว้และรายงานชนิดข้อผิดพลาดสอดคล้องกัน |
| ตรวจ skill โฟลเดอร์เดียว | ชื่อ skill ที่ถูกต้องถูกแจ้งว่าไม่ตรงโฟลเดอร์ | เทียบกับชื่อโฟลเดอร์จริง แยกจาก path ที่ใช้รายงาน |
| Manifest แบบไม่ strict ซ่อนคำเตือน | ผู้ใช้อาจไม่รู้ว่ามีไฟล์หรือโฟลเดอร์ที่ไม่ได้ตรวจครบ | ส่งคำเตือนไป stderr; strict mode ไม่สร้าง manifest เมื่อมีคำเตือน |
| ไม่เคยยืนยันแพ็กเกจที่ติดตั้งจริง | การทดสอบจาก source อาจไม่พบไฟล์ตกหล่นหรือ entry point เสีย | Build source archive และ wheel แล้วติดตั้ง/ทดสอบใน environment ใหม่ที่อยู่นอก checkout |

เพิ่มการปฏิเสธอักขระควบคุมและ bidi ในชื่อไฟล์ โดยยังรองรับชื่อไฟล์ภาษาไทยตามปกติ คงข้อจำกัดจำนวนไฟล์ ปริมาณข้อมูล ความซับซ้อน YAML และขนาด baseline ไว้

## ผล CI ที่ตรวจสอบแล้ว

Implementation commit: [1212edf83860cd791a890c8317797418cf6f4b7a](https://github.com/moscamara/hermes-agent-skills-toolkit/commit/1212edf83860cd791a890c8317797418cf6f4b7a)

[GitHub Actions run 49278020339](https://github.com/moscamara/hermes-agent-skills-toolkit/actions/runs/49278020339)

| ระบบ | Python ที่ใช้จริง | Unit tests | Build และติดตั้ง wheel |
|---|---|---|---|
| Ubuntu | 3.10.22 | ผ่าน 37 ข้อ | ผ่าน |
| Ubuntu | 3.12.16 | ผ่าน 37 ข้อ | ผ่าน |
| Ubuntu | 3.13.18 | ผ่าน 37 ข้อ | ผ่าน |
| macOS | 3.13.17 | ผ่าน 37 ข้อ | ผ่าน |
| Windows | 3.13.17 | ผ่าน 36 ข้อ ข้าม 1 ข้อ | ผ่าน |

Windows ข้ามเฉพาะ FIFO เพราะระบบไม่รองรับ ส่วน **hard-link test ผ่านจริง** ไม่ได้ถูกลบหรือข้าม ชุดทดสอบมี 37 ข้อไม่ซ้ำ เมื่อนำไปรันทั้ง 5 jobs รวมผ่าน 184 ครั้งและข้าม 1 ครั้ง

ทุก job ตรวจ skills ที่ให้มาทั้ง 3 รายการด้วย strict mode โดยไม่พบ findings การทดสอบแพ็กเกจครอบคลุม import จาก environment ที่ติดตั้งจริง, CLI, version, license, manifest, การตรวจพบไฟล์เปลี่ยน และการปกปิด synthetic token

## Dependencies และประวัติ Git

- Runtime ที่ติดตั้งจริงคือ PyYAML 6.0.4 ตรวจด้วย pip-audit 2.10.1 แล้วไม่พบช่องโหว่ที่ฐานข้อมูลรายงาน
- ตรวจ environment สำหรับ runtime/build/audit เพิ่มอีก 33 packages ไม่พบช่องโหว่ที่รายงานและไม่มีรายการถูกข้าม
- ตรวจประวัติก่อนเริ่มแก้ทั้งหมดที่เข้าถึงได้จาก 7 refs ที่พบ: 7 commits, 5 trees, 30 เนื้อหาไฟล์ไม่ซ้ำ รวม 58,592 bytes พร้อมคำนวณ Git blob hash ยืนยันครบ
- detect-secrets 1.5.0 ใช้ 27 detectors โดยไม่ส่ง credential ไปยืนยัน ไม่พบ secret ในเนื้อหาไฟล์หรือ commit messages
- Entropy findings ใน metadata/ref 95 รายการตรวจเป็นรายตัวแล้วตรงกับ Git object IDs หรือ digest ที่ใช้บันทึกหลักฐาน ไม่มีรายการค้าง
- ตรวจ source candidate 23 ไฟล์แยกจากประวัติเก่าแล้วไม่พบ secret
- Bandit รายงาน 3 จุด: SafeLoader subclass 1 จุด และการใช้ subprocess ในสคริปต์ทดสอบแพ็กเกจ 2 จุด ตรวจแล้วเป็นการใช้งานตามขอบเขตที่ตั้งใจ ไม่มีการปิดกฎเพื่อทำให้รายงานดูสะอาด

ผลเหล่านี้เป็นหลักฐาน ณ วันที่ตรวจ ไม่ใช่การรับประกันว่าจะไม่มีช่องโหว่หรือข้อมูลส่วนตัวรูปแบบอื่น

## การดูแลต่อหลังเผยแพร่

CI ใช้สิทธิ์อ่าน repository, ไม่คง checkout credentials, และ pin GitHub Actions ด้วย commit SHA เต็ม Dependencies หลักและเครื่องมือ build ถูก pin รุ่น มี Dependabot และการตรวจตามกำหนดรายสัปดาห์

เปิด GitHub private vulnerability reporting เมื่อเปลี่ยน repository เป็น Public และใช้ช่องทางตาม [SECURITY.md](../SECURITY.md) โดยไม่โพสต์ exploit, token หรือข้อมูลส่วนตัวใน public issue

ขอบเขตการใช้งานคือการตรวจโฟลเดอร์ที่แยกเตรียมไว้และไม่มีโปรเซสอื่นแก้ไขพร้อมกัน เครื่องมือนี้ไม่ใช่ sandbox หรือระบบตรวจจับ malware/prompt injection และ manifest ยืนยันได้เฉพาะการเปลี่ยนเนื้อหาเมื่อเทียบกับ baseline ที่เชื่อถือได้

การทดสอบ integration กับ Hermes/Codex รุ่นที่ระบุ และการตรวจโดยผู้เชี่ยวชาญอิสระ ยังเป็นงานต่อยอดก่อนยกระดับคำกล่าวอ้างไปสู่การใช้เป็น security gate ใน production

## เอกสารอ้างอิงในโปรเจกต์

- [TEST_REPORT.md](TEST_REPORT.md): ผลทดสอบและลิงก์ CI
- [SECURITY_REVIEW.md](SECURITY_REVIEW.md): finding, remediation และข้อจำกัด
- [README.md](../README.md): วิธีใช้และขอบเขต
- [CHANGELOG.md](../CHANGELOG.md): สิ่งที่เปลี่ยนใน 0.1.2

ความพร้อมในการเผยแพร่ไม่ได้ยืนยันผลการสมัครโครงการสนับสนุน open source ควรใช้ข้อมูลบทบาท maintainer การใช้งาน และผลกระทบที่ตรวจสอบได้จริงในการสมัคร
