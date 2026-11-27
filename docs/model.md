# Graph model

```
(:Victim {id, loss, incident})     incident: which scam the loss belongs to
(:Account {id, kind, opening_balance})   kind: bank | crypto_exchange; opening_balance: the holder's own money
(:Cashout {id})                  where money left the traceable system
(:Freeze {at, balance})
(:Rule {id, name, summary})

(:Victim)-[:SENT {seq, at, amount}]->(:Account)
(:Account)-[:MOVED {seq, at, amount}]->(:Account)
(:Account)-[:WITHDREW {seq, at, amount}]->(:Cashout)
(:Account)-[:FROZEN]->(:Freeze)

(:Victim)-[:REACHES {since}]->(:Account)                       computed by Cypher: a time-ordered route exists (needed, not proof)
(:Account)-[:CARRIED {rule, victim, seq, at, amount}]->(:Account|:Cashout)   traced rules
(:Victim)-[:CLAIMS {rule, amount}]->(:Account)                 every rule
(:Account)-[:LEFT_OVER {rule, amount}]->(:Freeze)              ratio rules when claims run out; traced rules for the holder's money
(:Account)-[:PROMISED {incident, amount}]->(:Freeze)           only with several incidents: what a separate per-incident file would promise
```

`seq` keeps the input order for events with the same timestamp. Amounts are integer won. Under the rolling share each payout is split into whole won by largest remainder, and the replay carries those whole won forward, so for every account and victim: sent in + `CARRIED` in − `CARRIED` out = `CLAIMS`.

## Load-time checks

Replaying the events in time order must never take an account below zero, must end at each account's frozen balance, and each victim's `SENT` total must equal their stated loss. A case that fails these checks is refused before anything is written.

## Assumptions

- Accounts are settled in freeze order, then by id; the cap across accounts is applied in that order.
- Rounding: largest remainder, ties to the victim who paid in first, then by id. The rounding rule in the regulator's notice was not checked; this is an assumption.
- Money that is not a victim's enters only as an account's opening balance (the holder's own money). Deposits from unrelated people during the day are not modelled yet.
