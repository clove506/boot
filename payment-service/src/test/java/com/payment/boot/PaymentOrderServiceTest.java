package com.payment.boot;

import com.payment.boot.domain.PaymentRequest;
import com.payment.boot.domain.PaymentResponse;
import com.payment.boot.domain.PaymentStatus;
import com.payment.boot.service.ChannelRateLimiter;
import com.payment.boot.service.PaymentOrderService;
import com.payment.boot.service.SimulatedChannelGateway;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

import java.math.BigDecimal;

import static org.junit.jupiter.api.Assertions.*;

class PaymentOrderServiceTest {

    private SimulatedChannelGateway gateway;
    private ChannelRateLimiter rateLimiter;
    private PaymentOrderService service;

    @BeforeEach
    void setUp() {
        gateway = new SimulatedChannelGateway();
        rateLimiter = new ChannelRateLimiter(5, 1000);
        service = new PaymentOrderService(gateway, rateLimiter);
    }

    @Test
    void happyPathPaymentAndRefund() {
        PaymentResponse created = service.createPayment(
                new PaymentRequest("idem-happy-1", "STRIPE_US", new BigDecimal("199.95"), "USD"));

        assertEquals(PaymentStatus.SUCCEEDED, created.status());
        assertFalse(created.idempotentReplay());
        assertNotNull(created.channelReference());
        assertEquals(1, service.getLedgerEntries().size());

        PaymentResponse refunded = service.refundOrder(created.orderId());
        assertEquals(PaymentStatus.REFUNDED, refunded.status());
        assertEquals(2, service.getLedgerEntries().size());
    }
}
