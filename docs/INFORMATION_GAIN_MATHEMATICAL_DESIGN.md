# TRACEWISE 3.0 – Information Gain & Cost Mathematical Design

## 1. Expected Information Gain

$$IG(Q) = H(H \mid E) - \sum_{k=1}^{15} P(o_k \mid E, Q)\, H(H \mid E, o_k)$$

where $P(o_k \mid H, Q) = \Phi\left(\frac{e_k - \mu_{H,f}}{\sigma_{H,f}}\right) - \Phi\left(\frac{e_{k-1} - \mu_{H,f}}{\sigma_{H,f}}\right)$ uses the learned Phase 3 Gaussian mean $\mu_{H,f}$ and floored standard deviation $\sigma_{H,f} = \max(\sigma^{\text{train}}_{H,f}, 0.25\,s_{\text{normal},f}, 10^{-3})$, normalized so $\sum_k P(o_k \mid H, Q) = 1$.

**Assumption:** Grid-discretized marginal Gaussian likelihoods are used to estimate single-step EIG efficiently; full joint covariance updates are performed when integrating the actual returned observation via Phase 4.

## 2. Cost-Aware Utility

$$\text{EffectiveCost}(Q) = c_{\text{res}}(Q) + 0.25 \cdot \frac{\text{latency}_{\text{ms}}(Q)}{100.0}, \qquad \text{Utility}(Q) = \frac{IG(Q)}{\max(\text{EffectiveCost}(Q), 0.1)}$$
