package com.payment.boot.domain;

import java.util.EnumSet;
import java.util.Set;

/**
 * Payment order finite state machine.
 * Prevents illegal state reversals (e.g., SUCCEEDED -> FAILED or REFUNDED -> SUCCEEDED).
 */
public enum PaymentStatus {
    INIT,
    PROCESSING,
    SUCCEEDED,
    FAILED,
    UNKNOWN_TIMEOUT,
    REFUNDED;

    public boolean canTransitionTo(PaymentStatus target) {
        Set<PaymentStatus> allowed = switch (this) {
            case INIT -> EnumSet.of(PROCESSING, FAILED);
            case PROCESSING -> EnumSet.of(SUCCEEDED, FAILED, UNKNOWN_TIMEOUT);
            case UNKNOWN_TIMEOUT -> EnumSet.of(SUCCEEDED, FAILED);
            case SUCCEEDED -> EnumSet.of(REFUNDED);
            case FAILED, REFUNDED -> EnumSet.noneOf(PaymentStatus.class);
        };
        return allowed.contains(target);
    }
}
