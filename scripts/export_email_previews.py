"""Generate static HTML previews of the transactional emails + policy certificate.

Run:  python scripts/export_email_previews.py
Outputs in /app/email_previews/
"""
import os
import sys
from pathlib import Path

# Make backend package importable
BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from email_service import policy_confirmation_html, bank_instructions_html  # noqa: E402
from templates import policy_certificate_html  # noqa: E402

OUT = Path("/app/email_previews")
OUT.mkdir(parents=True, exist_ok=True)

sample_quote = {
    "brand": "Volkswagen",
    "model": "Golf",
    "year": 2020,
    "license_plate": "1234-ABC",
    "driver_age": 32,
    "days": 7,
    "coverage": "Terceros + Lunas, Robo e Incendio",
}

sample_policy_active = {
    "reference": "VOL-0A1B2C3D",
    "amount": 106.09,
    "currency": "eur",
    "method": "card",
    "status": "active",
    "holder_name": "Laura García",
    "email": "laura@example.com",
    "created_at": "2026-05-02T10:00:00+00:00",
    "activated_at": "2026-05-02T10:00:15+00:00",
    "quote_id": "demo",
}

sample_policy_pending = {
    "reference": "VOL-9X8Y7Z6W",
    "amount": 106.09,
    "currency": "eur",
    "method": "bank_transfer",
    "status": "pending_payment",
    "holder_name": "Marco Fernández",
    "email": "marco@example.com",
    "created_at": "2026-05-02T11:00:00+00:00",
    "quote_id": "demo",
}

sample_bank = {
    "iban": "ES76 1234 5678 9012 3456 7890",
    "beneficiary": "Volaria Seguros S.L.",
    "bic": "CAIXESBBXXX",
}


def write(name: str, content: str) -> Path:
    path = OUT / name
    path.write_text(content, encoding="utf-8")
    return path


def main() -> None:
    outputs = []
    outputs.append(write("email_policy_confirmation.html",
                         policy_confirmation_html(sample_policy_active, sample_quote)))
    outputs.append(write("email_bank_instructions.html",
                         bank_instructions_html(sample_policy_pending, sample_quote, sample_bank)))
    outputs.append(write("policy_certificate_active.html",
                         policy_certificate_html(sample_policy_active, sample_quote)))
    outputs.append(write("policy_certificate_pending.html",
                         policy_certificate_html(sample_policy_pending, sample_quote)))

    # Index page to browse them
    index_html = """<!doctype html>
<html lang="es"><head><meta charset="utf-8"/>
<title>Volaria · Previews HTML</title>
<link href="https://fonts.googleapis.com/css2?family=Outfit:wght@800;900&family=IBM+Plex+Sans:wght@500;700&display=swap" rel="stylesheet"/>
<style>
body{font-family:'IBM Plex Sans',sans-serif;background:#F8F9FA;padding:60px 24px;color:#0A0A0A;margin:0;}
h1{font-family:'Outfit',sans-serif;font-weight:900;letter-spacing:-0.02em;font-size:48px;margin:0 0 8px;}
p{color:#555;font-weight:500;}
ul{list-style:none;padding:0;max-width:680px;margin:40px 0;}
li{border:2px solid #0A0A0A;border-radius:14px;background:#FFFFFF;padding:18px 22px;margin-bottom:14px;box-shadow:6px 6px 0 #0A0A0A;display:flex;justify-content:space-between;align-items:center;}
a{font-weight:900;color:#0055FF;text-decoration:none;}
a:hover{color:#FF007F;}
.wrap{max-width:680px;margin:0 auto;}
</style></head><body><div class="wrap">
<h1>Previews Volaria</h1>
<p>HTMLs estáticos con datos de muestra. Ábrelos en el navegador para verlos.</p>
<ul>
  <li><span>✉️ Email · Confirmación de póliza (tarjeta)</span><a href="email_policy_confirmation.html">Abrir →</a></li>
  <li><span>✉️ Email · Instrucciones de transferencia</span><a href="email_bank_instructions.html">Abrir →</a></li>
  <li><span>📄 Certificado de póliza (ACTIVA)</span><a href="policy_certificate_active.html">Abrir →</a></li>
  <li><span>📄 Certificado de póliza (PENDIENTE)</span><a href="policy_certificate_pending.html">Abrir →</a></li>
</ul>
</div></body></html>
"""
    outputs.append(write("index.html", index_html))

    print("Generated HTML previews:")
    for p in outputs:
        print(f"  - {p}  ({os.path.getsize(p):,} bytes)")


if __name__ == "__main__":
    main()
