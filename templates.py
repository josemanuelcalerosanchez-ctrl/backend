"""Static HTML templates for public-facing pages (policy certificate)."""


def _money(amount: float, currency: str) -> str:
    if (currency or "eur").lower() == "eur":
        return f"{amount:.2f}€"
    return f"{currency.upper()} {amount:.2f}"


def policy_certificate_html(policy: dict, quote: dict) -> str:
    ref = policy.get("reference", "-")
    brand = quote.get("brand", "")
    model = quote.get("model", "")
    year = quote.get("year", "-")
    plate = quote.get("license_plate", "-")
    days = quote.get("days", "-")
    coverage = quote.get("coverage", "-")
    age = quote.get("driver_age", "-")
    amount = _money(policy.get("amount", 0.0), policy.get("currency", "eur"))
    method = "Tarjeta" if policy.get("method") == "card" else "Transferencia"
    status = policy.get("status", "-")
    status_label = {"active": "ACTIVA", "pending_payment": "PENDIENTE DE PAGO", "cancelled": "CANCELADA"}.get(status, status.upper())
    status_color = {"active": "#C4FF00", "pending_payment": "#FF007F", "cancelled": "#0A0A0A"}.get(status, "#C4FF00")
    holder = policy.get("holder_name") or policy.get("email") or "-"
    created_at = (policy.get("created_at") or "").split("T")[0]
    activated_at = (policy.get("activated_at") or "").split("T")[0] or "-"

    return f"""<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>Certificado {ref} · Volaria</title>
<link rel="preconnect" href="https://fonts.googleapis.com" />
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
<link href="https://fonts.googleapis.com/css2?family=Outfit:wght@600;800;900&family=IBM+Plex+Sans:wght@400;500;600;700&display=swap" rel="stylesheet" />
<style>
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0; background: #F8F9FA; color: #0A0A0A;
    font-family: 'IBM Plex Sans', system-ui, sans-serif;
    font-weight: 500; padding: 40px 20px;
  }}
  h1, h2, h3, .display {{ font-family: 'Outfit', sans-serif; letter-spacing: -0.02em; font-weight: 900; }}
  .sheet {{
    max-width: 820px; margin: 0 auto; background: #FFFFFF;
    border: 2px solid #0A0A0A; border-radius: 20px;
    box-shadow: 8px 8px 0 #0A0A0A; overflow: hidden;
  }}
  .head {{ background: #0A0A0A; color: #FFFFFF; padding: 28px 40px; display: flex; align-items: center; justify-content: space-between; gap: 16px; flex-wrap: wrap; }}
  .logo {{ display: flex; align-items: center; gap: 10px; }}
  .logo-mark {{ width: 40px; height: 40px; background: #C4FF00; color: #0A0A0A; border-radius: 10px; display: grid; place-items: center; font-weight: 900; font-size: 22px; }}
  .badge {{
    display: inline-block; padding: 8px 14px; border-radius: 999px;
    border: 2px solid #0A0A0A; background: {status_color};
    color: {"#0A0A0A" if status == "active" else "#FFFFFF" if status == "cancelled" else "#FFFFFF"};
    font-weight: 900; font-size: 12px; letter-spacing: 0.15em;
  }}
  .body {{ padding: 40px; }}
  .ref-card {{ background: #C4FF00; border: 2px solid #0A0A0A; border-radius: 16px; padding: 24px 28px; margin-bottom: 28px; }}
  .ref-card .label {{ font-weight: 900; font-size: 11px; letter-spacing: 0.2em; }}
  .ref-card .value {{ font-family: 'Outfit', sans-serif; font-weight: 900; font-size: 40px; line-height: 1; margin-top: 6px; letter-spacing: -0.01em; }}
  .section-title {{ font-size: 11px; font-weight: 900; letter-spacing: 0.2em; color: #0055FF; margin: 28px 0 12px; }}
  .grid {{ display: grid; grid-template-columns: repeat(2, 1fr); gap: 14px; }}
  .field {{ border: 2px solid #0A0A0A; border-radius: 12px; padding: 14px 16px; background: #F8F9FA; }}
  .field .k {{ font-size: 10px; font-weight: 900; color: rgba(0,0,0,.55); letter-spacing: 0.15em; }}
  .field .v {{ font-weight: 700; font-size: 16px; margin-top: 2px; }}
  .total {{ background: #0055FF; color: #FFFFFF; border: 2px solid #0A0A0A; border-radius: 16px; padding: 20px 24px; display: flex; align-items: center; justify-content: space-between; margin-top: 24px; }}
  .total .k {{ font-size: 11px; font-weight: 900; letter-spacing: 0.2em; opacity: .85; }}
  .total .v {{ font-family: 'Outfit', sans-serif; font-weight: 900; font-size: 36px; }}
  .note {{ font-size: 12px; color: rgba(0,0,0,.6); line-height: 1.55; margin-top: 28px; }}
  .foot {{ background: #0A0A0A; color: #C4FF00; padding: 16px 40px; font-size: 12px; font-weight: 700; }}
  .btn {{
    display: inline-flex; align-items: center; gap: 8px;
    padding: 12px 20px; background: #C4FF00; color: #0A0A0A;
    border: 2px solid #0A0A0A; border-radius: 10px;
    font-weight: 900; text-decoration: none;
    box-shadow: 4px 4px 0 #0A0A0A;
  }}
  .toolbar {{ max-width: 820px; margin: 0 auto 16px; display: flex; justify-content: flex-end; gap: 8px; }}
  @media print {{
    body {{ padding: 0; background: #FFFFFF; }}
    .toolbar {{ display: none; }}
    .sheet {{ box-shadow: none; border: none; }}
  }}
</style>
</head>
<body>
  <div class="toolbar">
    <a href="/" class="btn" style="background:#FFFFFF;">← Inicio</a>
    <a href="javascript:window.print()" class="btn">🖨  Imprimir</a>
  </div>

  <section class="sheet">
    <header class="head">
      <div class="logo">
        <span class="logo-mark">V</span>
        <strong class="display" style="font-size:22px;">Volaria</strong>
        <span style="opacity:.7;font-size:12px;margin-left:8px;font-weight:700;">Certificado de seguro</span>
      </div>
      <span class="badge">PÓLIZA {status_label}</span>
    </header>

    <div class="body">
      <div class="ref-card">
        <div class="label">REFERENCIA DE PÓLIZA</div>
        <div class="value">{ref}</div>
      </div>

      <div class="section-title">VEHÍCULO</div>
      <div class="grid">
        <div class="field"><div class="k">MARCA / MODELO</div><div class="v">{brand} {model}</div></div>
        <div class="field"><div class="k">AÑO</div><div class="v">{year}</div></div>
        <div class="field"><div class="k">MATRÍCULA</div><div class="v" style="font-family:'IBM Plex Mono',monospace;">{plate}</div></div>
        <div class="field"><div class="k">EDAD DEL CONDUCTOR</div><div class="v">{age}</div></div>
      </div>

      <div class="section-title">COBERTURA</div>
      <div class="grid">
        <div class="field"><div class="k">MODALIDAD</div><div class="v">{coverage}</div></div>
        <div class="field"><div class="k">DURACIÓN</div><div class="v">{days} días</div></div>
        <div class="field"><div class="k">TITULAR</div><div class="v">{holder}</div></div>
        <div class="field"><div class="k">MÉTODO DE PAGO</div><div class="v">{method}</div></div>
      </div>

      <div class="section-title">FECHAS</div>
      <div class="grid">
        <div class="field"><div class="k">EMITIDA</div><div class="v">{created_at or "-"}</div></div>
        <div class="field"><div class="k">ACTIVADA</div><div class="v">{activated_at}</div></div>
      </div>

      <div class="total">
        <div>
          <div class="k">TOTAL PAGADO</div>
          <div class="v">{amount}</div>
        </div>
        <div style="text-align:right;">
          <div class="k">MÉTODO</div>
          <div class="v" style="font-size:16px;">{method}</div>
        </div>
      </div>

      <p class="note">
        Este documento es un certificado informativo emitido por Volaria Seguros S.L. La cobertura indicada aplica exclusivamente durante el período contratado y para el vehículo especificado. Conserva esta referencia para cualquier gestión o parte. Para dudas, responde al email de confirmación o contáctanos desde volaria.com/contacto.
      </p>
    </div>

    <div class="foot">Volaria Seguros · Hecho con ★ en Barcelona · www.volaria.com</div>
  </section>
</body>
</html>
"""
