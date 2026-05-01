"""Transactional email via Resend (with graceful no-op fallback)."""
import logging
import os
from typing import Optional

logger = logging.getLogger(__name__)

_resend = None
try:
    import resend as _resend_mod
    _resend = _resend_mod
except Exception:
    _resend = None


def _api_key() -> Optional[str]:
    key = os.environ.get("RESEND_API_KEY", "").strip()
    return key or None


def _from_addr() -> str:
    return os.environ.get("FROM_EMAIL", "Volaria <noreply@volaria.com>")


def is_enabled() -> bool:
    return bool(_resend and _api_key())


async def send_email(to: str, subject: str, html: str) -> bool:
    """Send an email through Resend. Returns True if sent, False if disabled/failed."""
    if not is_enabled():
        logger.info("[email DISABLED] to=%s subject=%s", to, subject)
        return False
    try:
        _resend.api_key = _api_key()
        _resend.Emails.send({
            "from": _from_addr(),
            "to": [to],
            "subject": subject,
            "html": html,
        })
        logger.info("Email sent to %s via Resend", to)
        return True
    except Exception as e:
        logger.exception("Resend send failed: %s", e)
        return False


def _money(amount: float, currency: str) -> str:
    symbol = "€" if currency.lower() == "eur" else currency.upper() + " "
    if currency.lower() == "eur":
        return f"{amount:.2f}{symbol}"
    return f"{symbol}{amount:.2f}"


def policy_confirmation_html(policy: dict, quote: dict) -> str:
    days = quote.get("days", "-")
    brand = quote.get("brand", "")
    model = quote.get("model", "")
    plate = quote.get("license_plate", "")
    amount = _money(policy.get("amount", 0.0), policy.get("currency", "eur"))
    ref = policy.get("reference", "-")
    coverage = quote.get("coverage", "-")

    return f"""
    <div style="font-family:'IBM Plex Sans',Arial,sans-serif;background:#F8F9FA;padding:40px 20px;color:#0A0A0A;">
      <div style="max-width:560px;margin:0 auto;background:#FFFFFF;border:2px solid #0A0A0A;border-radius:16px;box-shadow:6px 6px 0 #0A0A0A;overflow:hidden;">
        <div style="background:#C4FF00;padding:28px 32px;border-bottom:2px solid #0A0A0A;">
          <div style="font-weight:900;font-size:28px;letter-spacing:-0.02em;">Volaria</div>
          <div style="font-weight:700;font-size:14px;margin-top:6px;">★ Tu póliza está activa</div>
        </div>
        <div style="padding:32px;">
          <h1 style="font-size:24px;font-weight:900;margin:0 0 16px;letter-spacing:-0.02em;">¡Pago confirmado!</h1>
          <p style="margin:0 0 24px;color:#333;font-size:15px;line-height:1.5;">
            Tu seguro temporal ya está activo. Guarda este email como justificante.
          </p>
          <div style="background:#0055FF;color:#FFFFFF;border-radius:12px;padding:20px;margin-bottom:20px;">
            <div style="font-size:11px;font-weight:800;letter-spacing:0.15em;opacity:.8;">REFERENCIA</div>
            <div style="font-size:22px;font-weight:900;margin-top:4px;">{ref}</div>
          </div>
          <table style="width:100%;border-collapse:collapse;font-size:14px;">
            <tr><td style="padding:8px 0;color:#666;">Vehículo</td><td style="padding:8px 0;text-align:right;font-weight:700;">{brand} {model}</td></tr>
            <tr><td style="padding:8px 0;color:#666;">Matrícula</td><td style="padding:8px 0;text-align:right;font-weight:700;">{plate}</td></tr>
            <tr><td style="padding:8px 0;color:#666;">Duración</td><td style="padding:8px 0;text-align:right;font-weight:700;">{days} días</td></tr>
            <tr><td style="padding:8px 0;color:#666;">Cobertura</td><td style="padding:8px 0;text-align:right;font-weight:700;">{coverage}</td></tr>
            <tr><td style="padding:16px 0 0;font-weight:900;">Total pagado</td><td style="padding:16px 0 0;text-align:right;font-weight:900;">{amount}</td></tr>
          </table>
          <p style="margin:28px 0 0;color:#666;font-size:13px;line-height:1.5;">
            ¿Alguna duda? Responde a este email y te contestamos en menos de 1h hábil.
          </p>
        </div>
        <div style="background:#0A0A0A;color:#C4FF00;padding:16px 32px;font-size:12px;font-weight:700;">
          Volaria Seguros · Hecho con ★ en Barcelona
        </div>
      </div>
    </div>
    """


def bank_instructions_html(policy: dict, quote: dict, bank: dict) -> str:
    amount = _money(policy.get("amount", 0.0), policy.get("currency", "eur"))
    ref = policy.get("reference", "-")
    brand = quote.get("brand", "")
    model = quote.get("model", "")

    return f"""
    <div style="font-family:'IBM Plex Sans',Arial,sans-serif;background:#F8F9FA;padding:40px 20px;color:#0A0A0A;">
      <div style="max-width:560px;margin:0 auto;background:#FFFFFF;border:2px solid #0A0A0A;border-radius:16px;box-shadow:6px 6px 0 #0A0A0A;overflow:hidden;">
        <div style="background:#FF007F;color:#FFFFFF;padding:28px 32px;border-bottom:2px solid #0A0A0A;">
          <div style="font-weight:900;font-size:28px;letter-spacing:-0.02em;">Volaria</div>
          <div style="font-weight:700;font-size:14px;margin-top:6px;">Datos de la transferencia</div>
        </div>
        <div style="padding:32px;">
          <h1 style="font-size:22px;font-weight:900;margin:0 0 10px;letter-spacing:-0.02em;">Pendiente de pago</h1>
          <p style="margin:0 0 24px;color:#333;font-size:15px;">
            Realiza la transferencia con los datos abajo. Activaremos tu póliza del <b>{brand} {model}</b> en 1-2 días hábiles.
          </p>
          <div style="background:#C4FF00;border:2px solid #0A0A0A;border-radius:12px;padding:16px;margin-bottom:16px;">
            <div style="font-size:11px;font-weight:800;letter-spacing:0.15em;">CONCEPTO / REFERENCIA</div>
            <div style="font-size:22px;font-weight:900;margin-top:4px;">{ref}</div>
            <div style="font-size:12px;margin-top:4px;">⚡ Indica esta referencia exacta</div>
          </div>
          <table style="width:100%;border-collapse:collapse;font-size:14px;">
            <tr><td style="padding:8px 0;color:#666;">Importe</td><td style="padding:8px 0;text-align:right;font-weight:900;">{amount}</td></tr>
            <tr><td style="padding:8px 0;color:#666;">IBAN</td><td style="padding:8px 0;text-align:right;font-weight:700;">{bank.get('iban','')}</td></tr>
            <tr><td style="padding:8px 0;color:#666;">Beneficiario</td><td style="padding:8px 0;text-align:right;font-weight:700;">{bank.get('beneficiary','')}</td></tr>
            <tr><td style="padding:8px 0;color:#666;">BIC / SWIFT</td><td style="padding:8px 0;text-align:right;font-weight:700;">{bank.get('bic','')}</td></tr>
          </table>
        </div>
        <div style="background:#0A0A0A;color:#C4FF00;padding:16px 32px;font-size:12px;font-weight:700;">
          Volaria Seguros · Hecho con ★ en Barcelona
        </div>
      </div>
    </div>
    """
