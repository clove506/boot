package com.payment.boot.service;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

import java.util.ArrayDeque;
import java.util.Deque;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;

/**
 * Sliding-window per-channel rate limiter.
 */
@Component
public class ChannelRateLimiter {

    private final int maxRequests;
    private final long windowMs;
    private final Map<String, Deque<Long>> windows = new ConcurrentHashMap<>();

    public ChannelRateLimiter(
            @Value("${payment.rate-limit.max-requests:5}") int maxRequests,
            @Value("${payment.rate-limit.window-ms:1000}") long windowMs) {
        this.maxRequests = maxRequests;
        this.windowMs = windowMs;
    }

    public boolean tryAcquire(String channelId) {
        return tryAcquire(channelId, System.currentTimeMillis());
    }

    public boolean tryAcquire(String channelId, long nowMs) {
        Deque<Long> timestamps = windows.computeIfAbsent(channelId, k -> new ArrayDeque<>());
        synchronized (timestamps) {
            long cutoff = nowMs - windowMs;
            while (!timestamps.isEmpty() && timestamps.peekFirst() <= cutoff) {
                timestamps.pollFirst();
            }
            if (timestamps.size() >= maxRequests) {
                return false;
            }
            timestamps.addLast(nowMs);
            return true;
        }
    }

    public void reset() {
        windows.clear();
    }
}
