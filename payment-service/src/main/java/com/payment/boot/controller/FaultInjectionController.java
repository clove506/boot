package com.payment.boot.controller;

import com.payment.boot.service.ChannelRateLimiter;
import com.payment.boot.service.SimulatedChannelGateway;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import java.util.Map;

/**
 * Guarded fault injection endpoint. Only active when payment.fault-injection.enabled=true.
 */
@RestController
@RequestMapping("/internal/faults")
@ConditionalOnProperty(name = "payment.fault-injection.enabled", havingValue = "true")
public class FaultInjectionController {

    private final SimulatedChannelGateway channelGateway;
    private final ChannelRateLimiter rateLimiter;

    public FaultInjectionController(SimulatedChannelGateway channelGateway, ChannelRateLimiter rateLimiter) {
        this.channelGateway = channelGateway;
        this.rateLimiter = rateLimiter;
    }

    @PostMapping("/{channelId}")
    public Map<String, String> setFault(
            @PathVariable String channelId,
            @RequestParam SimulatedChannelGateway.FaultMode mode) {
        channelGateway.setFault(channelId, mode);
        return Map.of("channelId", channelId, "faultMode", mode.name());
    }

    @DeleteMapping
    public Map<String, String> clearFaults() {
        channelGateway.clearAllFaults();
        rateLimiter.reset();
        return Map.of("status", "CLEARED");
    }
}
