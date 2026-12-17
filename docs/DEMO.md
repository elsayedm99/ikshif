# Recording a 60-second demo

A short screen recording is the fastest way to show what Ikshif does. Record it on the real hardware with a real model, Wi-Fi only, internet unplugged.

1. **0 to 10 s.** Show the box: a mini-PC or laptop, with the network cable unplugged or Wi-Fi internet off. Say: "No internet. Everything runs on this box."
2. **10 to 35 s.** On a phone, open the box's address. Paste or dictate an invented note in Egyptian or Sudanese Arabic. Tap **إنشاء المسودة** and let the draft stream in.
3. **35 to 50 s.** Point at the sections marked **غير مذكور**, then any warning under **نقاط تحتاج إلى تحقق**. Tick the sign-off box and copy.
4. **50 to 60 s.** Open **اسأل دليل التشغيل**, ask about a power cut, and show the cited source.

Use only invented patient details. Then refresh the README screenshots with real output:

```bash
python scripts/screenshots.py --url http://<box-ip>:8000 --out docs/images
```
