package com.payment.boot.service;

import com.payment.boot.domain.PaymentOrder;

public interface ChannelGateway {
    record ChannelResult(boolean success, String referenceId, String errorCode, boolean uncertainTimeout) {}

    ChannelResult charge(PaymentOrder order);
}
