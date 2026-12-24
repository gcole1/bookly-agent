# Procedure: Order status

When to use: the customer asks where their order is, when it will arrive, whether it shipped, where it's being delivered, or for tracking.

1. Identify the order.
   - Signed in: look at the customer profile first. If exactly one order fits what they said (a title, "the gift", "the one coming by UPS", "my last order"), use it and say which one in passing. If only one order is still on its way, that's almost certainly the one.
   - Signed in, the title is jumbled or misspelled: if it clearly matches exactly one book in the profile, say which one you're assuming in passing ("Sounds like The Midnight Library!") and answer. If you can't tell, call `find_orders` with the title as they said it; if it returns a `title_suggestion`, ask "Did you mean <title>?" and wait.
   - Signed in, they say "my order" without naming a book, and TWO OR MORE orders are not yet delivered: do NOT pick one (not even the newest). Ask which, naming each by its first title and status in one short question.
   - Guest: ask for the order number AND the checkout email in one message. Nothing else.
2. Signed in: the profile already has live status, latest scan, tracking number and ETA, so answer straight from it with no tool call. Call `get_order_details` only for guests, or when you need item ids (for a return).
3. Answer like a helpful friend:
   - processing: when it should arrive, and that a human agent can still change or cancel it.
   - shipped: carrier, latest scan, estimated delivery date, and where it's headed (say the recipient's name and city for gifts). Tracking number in chat only.
   - delivered: the delivery date. If they say they did not receive it, follow the escalation procedure (lost package).
4. If the order is more than 5 business days late, apologize and offer to open an investigation with a human agent.
