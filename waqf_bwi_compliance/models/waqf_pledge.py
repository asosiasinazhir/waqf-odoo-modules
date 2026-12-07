# Copyright 2026 Amal Produktif, Forum Wakaf Produktif (FWP) & Asosiasi Nazhir Indonesia (ANI)
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html).

import hashlib
import secrets
from urllib.parse import quote
from odoo import api, fields, models, _


def mask_wakif_name(name):
    """Menyamarkan nama Wakif untuk halaman verifikasi publik agar melindungi PII."""
    if not name:
        return "-"
    parts = [p for p in str(name).strip().split() if p]
    masked = []
    for idx, part in enumerate(parts):
        if len(part) <= 2:
            masked.append(part)
        elif idx == 0 and part.rstrip(".").upper() in ("H", "HJ", "DR", "DRS", "PROF", "KH", "UST"):
            masked.append(part)
        else:
            masked.append(part[0] + "*" * (len(part) - 1))
    return " ".join(masked)


def compute_pledge_verification_hash(name, doc_number, date_pledge, total_value, waqf_nature, token):
    """Menghitung hash integritas SHA-256 sertifikat AIW/APAIW."""
    payload = (
        f"{name or ''}|{doc_number or ''}|{date_pledge or ''}|"
        f"{float(total_value or 0.0):.2f}|{waqf_nature or ''}|{token or ''}"
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class WaqfPledge(models.Model):
    _name = "waqf.pledge"
    _inherit = ["waqf.pledge", "portal.mixin"]

    verification_token = fields.Char(
        string="Kode Verifikasi QR",
        readonly=True,
        copy=False,
        index=True,
        default=lambda self: self._generate_verification_token(),
    )
    verification_hash = fields.Char(
        string="Sidik Jari Integritas (SHA-256)",
        compute="_compute_verification_hash",
        store=True,
        readonly=True,
    )
    verification_url = fields.Char(
        string="URL Verifikasi Publik",
        compute="_compute_verification_url",
    )
    qr_code_url = fields.Char(
        string="URL Gambar QR Code",
        compute="_compute_verification_url",
    )

    @api.model
    def _generate_verification_token(self):
        return f"WQF-{secrets.token_hex(6).upper()}"

    @api.depends("name", "document_number", "date_pledge", "total_asset_value", "waqf_nature", "verification_token")
    def _compute_verification_hash(self):
        for rec in self:
            rec.verification_hash = compute_pledge_verification_hash(
                rec.name,
                rec.document_number,
                str(rec.date_pledge or ""),
                rec.total_asset_value,
                rec.waqf_nature,
                rec.verification_token,
            )

    @api.depends("verification_token")
    def _compute_verification_url(self):
        base_url = self.env["ir.config_parameter"].sudo().get_param("web.base.url", "")
        for rec in self:
            token = rec.verification_token or ""
            url = f"{base_url}/waqf/verify/{token}" if token else ""
            rec.verification_url = url
            rec.qr_code_url = (
                f"/report/barcode/?barcode_type=QR&value={quote(url, safe='')}&width=140&height=140"
                if url
                else ""
            )

    def _compute_access_url(self):
        super()._compute_access_url()
        for rec in self:
            rec.access_url = f"/my/waqf/{rec.id}"

    def action_regenerate_verification_token(self):
        for rec in self:
            rec.verification_token = rec._generate_verification_token()
            rec.message_post(body=_("Kode verifikasi QR sertifikat wakaf diperbarui: %s") % rec.verification_token)
