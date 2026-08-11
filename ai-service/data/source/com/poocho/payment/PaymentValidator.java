package com.poocho.payment;

/**
 * Validates payments before they are submitted to the gateway.
 * Changed in release abc123 to reject requests without a currency.
 */
public class PaymentValidator {

    public void validate(Payment payment) {
        // Introduced in abc123: hard-fail when currency is absent.
        if (payment.getCurrency() == null) {
            throw new PaymentException("missing_currency");
        }
        if (payment.getAmount() <= 0) {
            throw new PaymentException("invalid_amount");
        }
    }
}
