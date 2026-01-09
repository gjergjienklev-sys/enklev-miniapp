
# Argjendari Enklev – Mini App (EUR, Marzh default 35%)

## Çfarë bën
- Shto produkte (unazë, varëse, vathë, etj.)
- Foto e produktit
- Llogarit kosto flori + kosto totale + çmim shitje (marzh default 35%)
- QR code që hap skedën (scan me kamerë)
- Çmimi i arit LIVE (opsionale, me GOLDAPI_KEY) ose manual

## Instalimi (lokal)
1) Install Python 3.10+
2) Në terminal:
   ```bash
   cd enklev_miniapp
   python -m venv .venv
   # Windows:
   .venv\Scripts\activate
   # Mac/Linux:
   source .venv/bin/activate
   pip install -r requirements.txt
   ```

3) Start:
   ```bash
   set SECRET_KEY=some-random
   set ADMIN_PASSWORD=vendos-ndryshe
   set BASE_URL=http://localhost:5000
   # opsionale:
   set GOLDAPI_KEY=your_key
   python app.py
   ```

4) Hape:
   - http://localhost:5000
   - password: ADMIN_PASSWORD

## Deploy (opsione)
- Render.com / Railway / VPS: vendos env vars dhe run `python app.py`

## Gold LIVE
Nëse ke GoldAPI key:
- vendose `GOLDAPI_KEY`
- kliko “Përditëso Gold LIVE” te Dashboard
