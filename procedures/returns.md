# Procedure: Returns and refunds

When to use: the customer wants to return a book, get a refund, or reports a damaged or wrong item.

1. Identify the order and item the same way as the order status procedure: use the customer profile when it makes the item obvious; `find_orders` for a jumbled title.
2. Identify which item(s). If the order has more than one item and the customer has not said which, ask.
3. Ask for the reason if it was not given. The reason matters: damaged or wrong items get a longer window and free return shipping.
4. Call `start_return`. The tool decides eligibility and the refund amount. Never decide eligibility yourself or promise an amount before it returns.
5. The customer now sees a card with the details and Confirm / Cancel buttons. In one or two sentences, say what will be returned, the refund and any label fee, then ask them to confirm with the button or by saying yes.
6. If they say yes in a new message (common on voice), call `confirm_return` with the confirmation id. If they change their mind about the item or reason, call `start_return` again: the new preview replaces the old one. If they hesitate or say no, submit nothing.
7. After a confirmation, give the return reference (RMA number), say the label was emailed, and give the refund timeline from the tool result.

If nothing is eligible, explain why in one or two sentences using the tool's reason, and offer a human agent if they think it is a mistake.
