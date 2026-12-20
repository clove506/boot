package com.payment.boot.domain;

import java.math.BigDecimal;
import java.time.Instant;

public class PaymentOrder {
    private final String orderId;
    private final String idempotencyKey;
    private final String channelId;
    private final BigDecimal amount;
    private final String currency;
    private PaymentStatus status;
    private String channelReference;
    private String failureReason;
    private final Instant createdAt;
    private Instant updatedAt;

    public PaymentOrder(String orderId, String idempotencyKey, String channelId, BigDecimal amount, String currency) {
        this.orderId = orderId;
        this.idempotencyKey = idempotencyKey;
        this.channelId = channelId;
        this.amount = amount;
        this.currency = currency;
        this.status = PaymentStatus.INIT;
        this.createdAt = Instant.now();
        this.updatedAt = this.createdAt;
    }

    public synchronized void transitionTo(PaymentStatus target) {
        if (!this.status.canTransitionTo(target)) {
            throw new IllegalStateException(
                    "Illegal payment status transition: " + this.status + " -> " + target + " for order " + orderId);
        }
        this.status = target;
        this.updatedAt = Instant.now();
    }

    public String getOrderId() { return orderId; }
    public String getIdempotencyKey() { return idempotencyKey; }
    public String getChannelId() { return channelId; }
    public BigDecimal getAmount() { return amount; }
    public String getCurrency() { return currency; }
    public PaymentStatus getStatus() { return status; }
    public String getChannelReference() { return channelReference; }
    public void setChannelReference(String channelReference) { this.channelReference = channelReference; }
    public String getFailureReason() { return failureReason; }
    public void setFailureReason(String failureReason) { this.failureReason = failureReason; }
    public Instant getCreatedAt() { return createdAt; }
    public Instant getUpdatedAt() { return updatedAt; }
}
