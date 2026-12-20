# Research corrections

## 20 December 2026 — Kanga EUR withdrawal fee floor

The initial fee table transcription assigned a EUR 5 minimum to Kanga Exchange's EUR withdrawal schedule. Direct inspection of the public interface on 20 December 2026, in both Polish and English, established the minimum as **EUR 1**, with a 1% fee and EUR 99 maximum. The PLN withdrawal floor is PLN 5. The research dataset and fee scenario calculations have been corrected. Earlier archived scenario entries are retained and labelled superseded, because they reflected the initial transcription and should not be used as evidence of a fee change.

Source: [Kanga Exchange EU fee table](https://trade.kangaexchange.eu/fees/). Browser QA test KANGA-04.

## Other observations

Bybit EU's public PLN deposit page displayed a BLIK identity verification prerequisite and a ZEN.COM temporary unavailability notice. This is a point-in-time logged-out interface observation, not an assertion about all accounts. A responsive-browser 390px viewport reported document scroll width of 1127px. This is a potential overflow finding, not a test of the native app or physical mobile device. See BYBIT-05–07 in `service_qa.json`.
