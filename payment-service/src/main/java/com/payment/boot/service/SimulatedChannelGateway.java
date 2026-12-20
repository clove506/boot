package com.payment.boot.service;

import com.payment.boot.domain.PaymentOrder;
import org.springframework.stereotype.Component;

import java.util.Map;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;

/**
 * Simulated international payment channel with deterministic fault injection hooks.
 */
@Component
public class SimulatedChannelGateway implements ChannelGateway {

    public enum FaultMode {
        NONE,
        CHANNEL_TIMEOUT,
        CHANNEL_500,
        INSUFFICIENT_FUNDS
    }

    private final Map<String, FaultMode> channelFaults = new ConcurrentHashMap<>();

    public void setFault(String channelId, FaultMode mode) {
        if (mode == null || mode == FaultMode.NONE) {
            channelFaults.remove(channelId);
        } else {
            channelFaults.put(channelId, mode);
        }
    }

    public void clearAllFaults() {
        channelFaults.clear();
    }

    public FaultMode getFault(String channelId) {
        return channelFaults.getOrDefault(channelId, FaultMode.NONE);
    }

    @Override
    public ChannelResult charge(PaymentOrder order) {
        FaultMode mode = getFault(order.getChannelId());
        return switch (mode) {
            case CHANNEL_TIMEOUT -> new ChannelResult(false, null, "CHANNEL_TIMEOUT", true);
            case CHANNEL_500 -> new ChannelResult(false, null, "CHANNEL_500_UNAVAILABLE", false);
            case INSUFFICIENT_FUNDS -> new ChannelResult(false, null, "INSUFFICIENT_FUNDS", false);
            case NONE -> new ChannelResult(true, "CH-" + UUID.randomUUID().toString().substring(0, 8), null, false);
        };
    }
}
