# ARONIC AI Vision

Dashboard ke Vision panel se image/screenshot do, sawal likho,
**Image samjhao** dabao. ARONIC OCR se text parhta hai, errors/buttons
pehchanta hai aur summary deta hai. Local vision model installed ho
(`ollama pull llava` ya moondream) to wohi istemal hota hai; na ho to
saaf note ata hai ke OCR se samjhaya hai.

- **Screen capture:** button dabane par browser ijazat mangta hai,
  sirf ek screenshot banta hai, recording nahi hoti.
- **Camera:** sirf confirm ke baad on hota hai, **● CAMERA ON**
  indicator nazar ata hai, Camera stop kabhi bhi band kar deta hai.
  Camera frame server par khud nahi jata.
- **Cloud vision:** alag checkbox ijazat + cloud mode dono lazmi hain.
  Local mode mein image bahir nahi jati.
- Region (x/y/w/h, 0..1) API se supported hai; crop ke liye Pillow
  chahiye, warna poori image parh kar note de diya jata hai.
- OCR ke liye `pytesseract` + Tesseract binary chahiye; na ho to
  status saaf `not_available` ata hai, jhoota text nahi banta.

API: `POST /api/beta/vision` (PIN protected)
`{action: status|analyze|capture|camera_start|camera_stop}`.
