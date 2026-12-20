package com.payment.boot.service;

import com.payment.boot.domain.LedgerEntry;
import com.payment.boot.domain.PaymentOrder;
import com.payment.boot.domain.PaymentRequest;
import com.payment.boot.domain.PaymentResponse;
import com.payment.boot.domain.PaymentStatus;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.web.server.ResponseStatusException;

import java.math.BigDecimal;
import java.time.Instant;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.CopyOnWriteArrayList;

@Service
public class PaymentOrderService {

    private static final Set<String> SUPPORTED_CURRENCIES = Set.of("USD", "EUR", "GBP", "SGD", "HKD", "JPY");
    private static final BigDecimal MAX_SINGLE_AMOUNT = new BigDecimal("1000000.00");

    private final ChannelGateway channelGateway;
    private final ChannelRateLimiter rateLimiter;
    private final Map<String, PaymentOrder> ordersById = new ConcurrentHashMap<>();
    private final Map<String, PaymentOrder> ordersByIdempotencyKey = new ConcurrentHashMap<>();
    private final List<LedgerEntry> ledger = new CopyOnWriteArrayList<>();

    public PaymentOrderService(ChannelGateway channelGateway, ChannelRateLimiter rateLimiter) {
        this.channelGateway = channelGateway;
        this.rateLimiter = rateLimiter;
    }

    public PaymentResponse createPayment(PaymentRequest request) {
        validateRequest(request);

        // Idempotency guard: return existing order without charging channel again
        PaymentOrder existing = ordersByIdempotencyKey.get(request.idempotencyKey());
        if (existing != null) {
            if (existing.getAmount().compareTo(request.amount()) != 0
                    || !existing.getCurrency().equals(request.currency())
                    || !existing.getChannelId().equals(request.channelId())) {
                throw new ResponseStatusException(HttpStatus.CONFLICT,
                        "Idempotency key reused with conflicting payload: " + request.idempotencyKey());
            }
            return PaymentResponse.from(existing, true);
        }

        // Channel rate-limit guard (HTTP 429)
        if (!rateLimiter.tryAcquire(request.channelId())) {
            throw new ResponseStatusException(HttpStatus.TOO_MANY_REQUESTS,
                    "Channel rate limit exceeded for channel " + request.channelId());
        }

        String orderId = "ORD-" + UUID.randomUUID().toString().substring(0, 10);
        PaymentOrder order = new PaymentOrder(
                orderId, request.idempotencyKey(), request.channelId(), request.amount(), request.currency());

        PaymentOrder raceWinner = ordersByIdempotencyKey.putIfAbsent(request.idempotencyKey(), order);
        if (raceWinner != null) {
            return PaymentResponse.from(raceWinner, true);
        }
        ordersById.put(orderId, order);

        order.transitionTo(PaymentStatus.PROCESSING);
        ChannelGateway.ChannelResult result = channelGateway.charge(order);

        if (result.success()) {
            order.setChannelReference(result.referenceId());
            order.transitionTo(PaymentStatus.SUCCEEDED);
            recordLedger(order, "DEBIT");
        } else if (result.uncertainTimeout()) {
            // Financial safety rule: NEVER blindly retry on uncertain timeout; mark UNKNOWN_TIMEOUT for reconciliation
            order.setFailureReason(result.errorCode());
            order.transitionTo(PaymentStatus.UNKNOWN_TIMEOUT);
        } else {
            order.setFailureReason(result.errorCode());
            order.transitionTo(PaymentStatus.FAILED);
        }

        return PaymentResponse.from(order, false);
    }

    public PaymentResponse getOrder(String orderId) {
        PaymentOrder order = ordersById.get(orderId);
        if (order == null) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND, "Order not found: " + orderId);
        }
        return PaymentResponse.from(order, false);
    }

    public PaymentResponse refundOrder(String orderId) {
        PaymentOrder order = ordersById.get(orderId);
        if (order == null) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND, "Order not found: " + orderId);
        }
        if (order.getStatus() == PaymentStatus.REFUNDED) {
            return PaymentResponse.from(order, true);
        }
        if (!order.getStatus().canTransitionTo(PaymentStatus.REFUNDED)) {
            throw new ResponseStatusException(HttpStatus.CONFLICT,
                    "Order cannot be refunded from status " + order.getStatus());
        }
        order.transitionTo(PaymentStatus.REFUNDED);
        recordLedger(order, "REFUND_CREDIT");
        return PaymentResponse.from(order, false);
    }

    public List<LedgerEntry> getLedgerEntries() {
        return List.copyOf(ledger);
    }

    private void recordLedger(PaymentOrder order, String type) {
        ledger.add(new LedgerEntry(
                "LDG-" + UUID.randomUUID().toString().substring(0, 8),
                order.getOrderId(),
                type,
                order.getAmount(),
                order.getCurrency(),
                Instant.now()
        ));
    }

    private void validateRequest(PaymentRequest request) {
        if (request == null) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "Request body is required");
        }
        if (request.idempotencyKey() == null || request.idempotencyKey().isBlank()) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "idempotencyKey is required");
        }
        if (request.channelId() == null || request.channelId().isBlank()) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "channelId is required");
        }
        if (request.amount() == null || request.amount().compareTo(BigDecimal.ZERO) <= 0) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "amount must be positive");
        }
        if (request.amount().scale() > 2) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "amount scale cannot exceed 2 decimal places");
        }
        if (request.amount().compareTo(MAX_SINGLE_AMOUNT) > 0) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "amount exceeds single transaction limit");
        }
        if (request.currency() == null || !SUPPORTED_CURRENCIES.contains(request.currency())) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "unsupported currency: " + request.currency());
        }
    }
}
