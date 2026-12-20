package com.payment.boot.controller;

import com.payment.boot.domain.LedgerEntry;
import com.payment.boot.domain.PaymentRequest;
import com.payment.boot.domain.PaymentResponse;
import com.payment.boot.service.PaymentOrderService;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.List;

@RestController
@RequestMapping("/api/v1/payments")
public class PaymentController {

    private final PaymentOrderService paymentOrderService;

    public PaymentController(PaymentOrderService paymentOrderService) {
        this.paymentOrderService = paymentOrderService;
    }

    @PostMapping
    public PaymentResponse createPayment(@RequestBody PaymentRequest request) {
        return paymentOrderService.createPayment(request);
    }

    @GetMapping("/{orderId}")
    public PaymentResponse getOrder(@PathVariable String orderId) {
        return paymentOrderService.getOrder(orderId);
    }

    @PostMapping("/{orderId}/refund")
    public PaymentResponse refundOrder(@PathVariable String orderId) {
        return paymentOrderService.refundOrder(orderId);
    }

    @GetMapping("/ledger")
    public List<LedgerEntry> getLedger() {
        return paymentOrderService.getLedgerEntries();
    }
}
