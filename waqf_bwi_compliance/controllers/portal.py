# Copyright 2026 Amal Produktif, Forum Wakaf Produktif (FWP) & Asosiasi Nazhir Indonesia (ANI)
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html).

from odoo import http, _
from odoo.exceptions import AccessError, MissingError
from odoo.http import request
from odoo.addons.portal.controllers.portal import CustomerPortal, pager as portal_pager
from ..models.waqf_pledge import mask_wakif_name


class WaqfPublicVerifyController(http.Controller):

    @http.route(["/waqf/verify", "/waqf/verify/<string:token>"], type="http", auth="public", website=False)
    def waqf_verify_certificate(self, token=None, query=None, **kwargs):
        search_val = (token or query or "").strip()
        pledge_data = None
        searched = bool(search_val)

        if search_val:
            pledge = request.env["waqf.pledge"].sudo().search(
                ["|", ("verification_token", "=", search_val), ("document_number", "=", search_val)],
                limit=1,
            )
            if pledge:
                nature_label = dict(pledge._fields["waqf_nature"].selection).get(pledge.waqf_nature, pledge.waqf_nature)
                pledge_data = {
                    "found": True,
                    "is_valid": pledge.state == "issued",
                    "state": pledge.state,
                    "name": pledge.name,
                    "document_number": pledge.document_number or "-",
                    "date_pledge": pledge.date_pledge,
                    "issued_date": pledge.issued_date,
                    "wakif_masked": mask_wakif_name(pledge.partner_id.name),
                    "nazhir_name": pledge.nazhir_id.name,
                    "nazhir_reg": pledge.nazhir_registration_number or "-",
                    "waqf_type": pledge.waqf_type_id.name,
                    "waqf_nature": nature_label,
                    "total_value_fmt": pledge.currency_id.format(pledge.total_asset_value),
                    "verification_token": pledge.verification_token,
                    "verification_hash": pledge.verification_hash,
                }

        return request.render(
            "waqf_bwi_compliance.waqf_public_verify_page",
            {
                "search_val": search_val,
                "searched": searched,
                "pledge_data": pledge_data,
            },
        )


class WaqfCustomerPortal(CustomerPortal):

    def _prepare_home_portal_values(self, counters):
        values = super()._prepare_home_portal_values(counters)
        if "waqf_pledge_count" in counters:
            partner = request.env.user.partner_id
            values["waqf_pledge_count"] = request.env["waqf.pledge"].search_count(
                [("partner_id", "=", partner.id)]
            )
        return values

    @http.route(["/my/waqf", "/my/waqf/page/<int:page>"], type="http", auth="user", website=False)
    def portal_my_waqf_pledges(self, page=1, sortby=None, **kw):
        partner = request.env.user.partner_id
        WaqfPledge = request.env["waqf.pledge"]
        domain = [("partner_id", "=", partner.id)]

        total = WaqfPledge.search_count(domain)
        pager = portal_pager(url="/my/waqf", total=total, page=page, step=self._items_per_page)
        pledges = WaqfPledge.search(domain, order="date_pledge desc, id desc", limit=self._items_per_page, offset=pager["offset"])

        values = self._prepare_portal_layout_values()
        values.update({
            "pledges": pledges,
            "page_name": "waqf_pledges",
            "pager": pager,
            "default_url": "/my/waqf",
            "total_perpetual": sum(
                pledges.filtered(lambda p: p.waqf_nature == "perpetual" and p.state == "issued").mapped("total_asset_value")
            ),
            "total_temporary": sum(
                pledges.filtered(lambda p: p.waqf_nature == "temporary" and p.state == "issued").mapped("total_asset_value")
            ),
        })
        return request.render("waqf_bwi_compliance.portal_my_waqf_pledges", values)

    @http.route(["/my/waqf/<int:pledge_id>"], type="http", auth="user", website=False)
    def portal_my_waqf_pledge_detail(self, pledge_id, access_token=None, **kw):
        try:
            pledge_sudo = self._document_check_access("waqf.pledge", pledge_id, access_token=access_token)
        except (AccessError, MissingError):
            return request.redirect("/my")

        values = {
            "pledge": pledge_sudo,
            "page_name": "waqf_pledge_detail",
        }
        return request.render("waqf_bwi_compliance.portal_my_waqf_pledge_detail", values)

    @http.route(["/my/waqf/<int:pledge_id>/certificate"], type="http", auth="user", website=False)
    def portal_my_waqf_certificate_pdf(self, pledge_id, access_token=None, **kw):
        try:
            pledge_sudo = self._document_check_access("waqf.pledge", pledge_id, access_token=access_token)
        except (AccessError, MissingError):
            return request.redirect("/my")

        return self._show_report(
            model=pledge_sudo,
            report_type="pdf",
            report_ref="waqf_core.action_report_waqf_certificate",
            download=True,
        )
