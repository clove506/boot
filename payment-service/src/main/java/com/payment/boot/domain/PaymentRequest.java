package com.payment.boot.domain;

import java.math.BigDecimal;

public record PaymentRequest(
        String idempotencyKey,
        String channelId,
        BigDecimal amount,
        String currency
) {}
