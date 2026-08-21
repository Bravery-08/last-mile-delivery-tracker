from flask import jsonify
from werkzeug.exceptions import HTTPException


class PricingError(Exception):
    """Raised by app.orders.pricing for business-rule pricing failures --
    an unserviceable pickup/drop area, or a rate card / COD config that
    hasn't been set up yet. Handled below, same flat {"error": "..."} shape
    every other error in this API already uses.
    """

    def __init__(self, message, status_code=422):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def register_error_handlers(app):
    @app.errorhandler(PricingError)
    def handle_pricing_error(e):
        return jsonify({"error": e.message}), e.status_code

    @app.errorhandler(HTTPException)
    def handle_http_exception(e):
        return jsonify({"error": e.description}), e.code

    @app.errorhandler(Exception)
    def handle_unexpected(e):
        app.logger.exception(e)
        return jsonify({"error": "internal server error"}), 500
