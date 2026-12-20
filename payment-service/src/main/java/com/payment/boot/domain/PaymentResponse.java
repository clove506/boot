package com.payment.boot.domain;

import java.math.BigDecimal;

public record PaymentResponse(
        String orderId,
        String idempotencyKey,
        String channelId,
        BigDecimal amount,
        String currency,
        PaymentStatus status,
        String channelReference,
        String failureReason,
        boolean idempotentReplay
) {
    public static PaymentResponse from(PaymentOrder order, boolean idempotentReplay) {
        return new PaymentResponse(
                order.getOrderId(),
                order.getIdempotencyKey(),
                order.getChannelId(),
                order.getAmount(),
                order.getCurrency(),
                order.getStatus(),
                order.getChannelReference(),
                order.getFailureReason(),
                idempotentReplay
        );
    }
}
