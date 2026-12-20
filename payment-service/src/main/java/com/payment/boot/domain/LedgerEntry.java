package com.payment.boot.domain;

import java.math.BigDecimal;
import java.time.Instant;

public record LedgerEntry(
        String entryId,
        String orderId,
        String type,
        BigDecimal amount,
        String currency,
        Instant recordedAt
) {}
