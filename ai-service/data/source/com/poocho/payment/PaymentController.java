package com.poocho.payment;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

public class PaymentController {

    private static final Logger log = LoggerFactory.getLogger(PaymentController.class);
    private final PaymentValidator validator = new PaymentValidator();
    private final PaymentGateway gateway = new PaymentGateway();

    public PaymentResult charge(Payment payment) {
        validator.validate(payment);
        PaymentResult result = gateway.submit(payment);
        log.info("Payment processed id={} amount={} currency={} status=OK",
                payment.getId(), payment.getAmount(), payment.getCurrency());
        return result;
    }
}
