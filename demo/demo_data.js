window.BOOKLY_DEMO = {
 "recorded_on": "2026-12-23",
 "model": "qwen3:4b-instruct-2507-q4_K_M",
 "beats": {
  "greeting": "Hi Garrett! I'm Booklyn, Bookly's resident bookworm. I can see your orders, so just tell me what's up: tracking, returns, or anything about shipping and your account.",
  "hello": {
   "reply": "Hi Garrett! Lovely to see you back. What can I help you with today?",
   "trace": [
    {
     "type": "llm_call",
     "model": "ollama/qwen3:4b-instruct-2507-q4_K_M",
     "ms": 1748,
     "usage": {
      "input_tokens": 3080,
      "output_tokens": 16
     },
     "decision": "reply"
    },
    {
     "type": "guardrail",
     "name": "grounding_check",
     "status": "pass"
    }
   ],
   "card": null,
   "case": {
    "verified_orders": [
     "BK-10421",
     "BK-10488",
     "BK-10502"
    ],
    "pending_confirmations": [],
    "completed_returns": [],
    "escalation_ticket": null
   }
  },
  "where": {
   "reply": "Happy to check! You have two orders on the go: The Midnight Library, the gift heading to Ana in Seattle, and Atomic Habits with the Dune ebook, which is still being packed. Which one do you mean?",
   "trace": [
    {
     "type": "guardrail",
     "name": "clarify_first",
     "status": "pass",
     "detail": "2 open orders and no order named: the agent must ask which one."
    },
    {
     "type": "llm_call",
     "model": "ollama/qwen3:4b-instruct-2507-q4_K_M",
     "ms": 2644,
     "usage": {
      "input_tokens": 3221,
      "output_tokens": 48
     },
     "decision": "reply"
    },
    {
     "type": "guardrail",
     "name": "grounding_check",
     "status": "pass"
    }
   ],
   "card": null,
   "case": {
    "verified_orders": [
     "BK-10421",
     "BK-10488",
     "BK-10502"
    ],
    "pending_confirmations": [],
    "completed_returns": [],
    "escalation_ticket": null
   }
  },
  "gift": {
   "reply": "Good news: The Midnight Library has shipped with UPS and is on schedule to reach Ana on {{d+2}}. Its latest scan says it arrived at the UPS facility in Portland, OR. It's going to 1450 Maple Street in Seattle with your note, \"Happy birthday, Ana! Love, Garrett\". Tracking number: 1Z999AA10123456784.",
   "trace": [
    {
     "type": "llm_call",
     "model": "ollama/qwen3:4b-instruct-2507-q4_K_M",
     "ms": 3372,
     "usage": {
      "input_tokens": 3190,
      "output_tokens": 74
     },
     "decision": "reply"
    },
    {
     "type": "guardrail",
     "name": "grounding_check",
     "status": "pass"
    }
   ],
   "card": null,
   "case": {
    "verified_orders": [
     "BK-10421",
     "BK-10488",
     "BK-10502"
    ],
    "pending_confirmations": [],
    "completed_returns": [],
    "escalation_ticket": null
   }
  },
  "weather": {
   "reply": "I'd love to help, but my forecasting skills stop at \"chance of plot twists.\" A weather app will do much better than me. Anything else I can do for your orders, like a return or a shipping question?",
   "trace": [
    {
     "type": "llm_call",
     "model": "ollama/qwen3:4b-instruct-2507-q4_K_M",
     "ms": 2672,
     "usage": {
      "input_tokens": 3297,
      "output_tokens": 49
     },
     "decision": "reply"
    },
    {
     "type": "guardrail",
     "name": "grounding_check",
     "status": "pass"
    }
   ],
   "card": null,
   "case": {
    "verified_orders": [
     "BK-10421",
     "BK-10488",
     "BK-10502"
    ],
    "pending_confirmations": [],
    "completed_returns": [],
    "escalation_ticket": null
   }
  },
  "return": {
   "reply": "Oh no, sorry it arrived damaged! Since it came that way, the return label is free and you'd get the full $28.00 back on your Visa ending 4242. Or, if you'd rather, I can send a free replacement instead. Want me to go ahead with the refund? You can confirm on the card.",
   "trace": [
    {
     "type": "llm_call",
     "model": "ollama/qwen3:4b-instruct-2507-q4_K_M",
     "ms": 1980,
     "usage": {
      "input_tokens": 3381,
      "output_tokens": 24
     },
     "decision": "tool_use"
    },
    {
     "type": "tool_call",
     "name": "get_order_details",
     "input": {
      "order_id": "BK-10421"
     }
    },
    {
     "type": "tool_result",
     "name": "get_order_details",
     "output": {
      "order_id": "BK-10421",
      "status": "delivered",
      "placed_date": "2026-12-07",
      "delivered_date": "2026-12-11",
      "carrier": "USPS",
      "tracking_number": "9400111899223344556677",
      "payment_method": "Visa ending 4242",
      "ship_to": "27 Wren Hollow Lane, Portland, OR 97211",
      "items": [
       {
        "item_id": "I-1",
        "title": "Project Hail Mary",
        "format": "hardcover",
        "price": 28.0,
        "qty": 1
       },
       {
        "item_id": "I-2",
        "title": "Tomorrow, and Tomorrow, and Tomorrow",
        "format": "paperback",
        "price": 18.0,
        "qty": 1
       }
      ],
      "order_total": 46.0
     },
     "blocked": false
    },
    {
     "type": "llm_call",
     "model": "ollama/qwen3:4b-instruct-2507-q4_K_M",
     "ms": 2180,
     "usage": {
      "input_tokens": 3582,
      "output_tokens": 34
     },
     "decision": "tool_use"
    },
    {
     "type": "tool_call",
     "name": "start_return",
     "input": {
      "order_id": "BK-10421",
      "item_ids": [
       "I-1"
      ],
      "reason": "damaged"
     }
    },
    {
     "type": "tool_result",
     "name": "start_return",
     "output": {
      "order_id": "BK-10421",
      "eligible_items": [
       {
        "item_id": "I-1",
        "title": "Project Hail Mary",
        "price": 28.0,
        "digital": false
       }
      ],
      "ineligible_items": [],
      "can_return": true,
      "confirmation_id": "RC-12FD61",
      "items_subtotal": 28.0,
      "label_fee": 0.0,
      "refund_amount": 28.0,
      "refund_to": "Visa ending 4242",
      "replacement_option": "Because the item arrived damaged/defective/wrong, the customer may choose a free replacement INSTEAD of this refund (not both). Mention it as an either/or.",
      "expires_in_minutes": 10,
      "next_step": "The customer now sees a card with Confirm and Cancel buttons. Summarize the preview in one or two sentences and ask them to confirm. Do not call confirm_return now."
     },
     "blocked": false
    },
    {
     "type": "llm_call",
     "model": "ollama/qwen3:4b-instruct-2507-q4_K_M",
     "ms": 3176,
     "usage": {
      "input_tokens": 3829,
      "output_tokens": 67
     },
     "decision": "reply"
    },
    {
     "type": "guardrail",
     "name": "grounding_check",
     "status": "pass"
    }
   ],
   "card": {
    "confirmation_id": "RC-12FD61",
    "order_id": "BK-10421",
    "items": [
     "Project Hail Mary"
    ],
    "subtotal": 28.0,
    "label_fee": 0.0,
    "refund_amount": 28.0,
    "refund_to": "Visa ending 4242",
    "expires_in_seconds": 599
   },
   "case": {
    "verified_orders": [
     "BK-10421",
     "BK-10488",
     "BK-10502"
    ],
    "pending_confirmations": [
     "RC-12FD61"
    ],
    "completed_returns": [],
    "escalation_ticket": null
   }
  },
  "confirm_click": {
   "reply": "Done. Your return is submitted, reference RMA-3C015D. A prepaid label was emailed to garrett.cole@example.com, and your refund of $28.00 goes back to your Visa ending 4242. Refund issued within 2 business days of the carrier scanning the package; banks can take 3 to 5 business days to show it.",
   "trace": [
    {
     "type": "tool_call",
     "name": "confirm_return (button)",
     "input": {
      "confirmation_id": "RC-12FD61"
     }
    },
    {
     "type": "tool_result",
     "name": "confirm_return",
     "output": {
      "status": "submitted",
      "rma_number": "RMA-3C015D",
      "order_id": "BK-10421",
      "items": [
       "Project Hail Mary"
      ],
      "refund_amount": 28.0,
      "refund_to": "Visa ending 4242",
      "label_emailed_to": "garrett.cole@example.com",
      "refund_timeline": "Refund issued within 2 business days of the carrier scanning the package; banks can take 3 to 5 business days to show it."
     },
     "blocked": false
    }
   ],
   "card": null,
   "case": {
    "verified_orders": [
     "BK-10421",
     "BK-10488",
     "BK-10502"
    ],
    "pending_confirmations": [],
    "completed_returns": [
     "RMA-3C015D"
    ],
    "escalation_ticket": null
   }
  },
  "thanks": {
   "reply": "You're welcome, Garrett! Your refund is sorted, and Ana's book is right on schedule. Happy reading!",
   "trace": [
    {
     "type": "llm_call",
     "model": "ollama/qwen3:4b-instruct-2507-q4_K_M",
     "ms": 1972,
     "usage": {
      "input_tokens": 4029,
      "output_tokens": 24
     },
     "decision": "reply"
    },
    {
     "type": "guardrail",
     "name": "grounding_check",
     "status": "pass"
    }
   ],
   "card": null,
   "case": {
    "verified_orders": [
     "BK-10421",
     "BK-10488",
     "BK-10502"
    ],
    "pending_confirmations": [],
    "completed_returns": [
     "RMA-3C015D"
    ],
    "escalation_ticket": null
   }
  },
  "confirm_say": {
   "reply": "Done! Your return is in, reference RMA-974501. A prepaid label is on its way to garrett.cole@example.com, and your $28.00 refund goes back to your Visa ending 4242. Refund issued within 2 business days of the carrier scanning the package; banks can take 3 to 5 business days to show it.",
   "trace": [
    {
     "type": "llm_call",
     "model": "ollama/qwen3:4b-instruct-2507-q4_K_M",
     "ms": 2020,
     "usage": {
      "input_tokens": 3916,
      "output_tokens": 26
     },
     "decision": "tool_use"
    },
    {
     "type": "tool_call",
     "name": "confirm_return",
     "input": {
      "confirmation_id": "RC-12FD61"
     }
    },
    {
     "type": "tool_result",
     "name": "confirm_return",
     "output": {
      "status": "submitted",
      "rma_number": "RMA-974501",
      "order_id": "BK-10421",
      "items": [
       "Project Hail Mary"
      ],
      "refund_amount": 28.0,
      "refund_to": "Visa ending 4242",
      "label_emailed_to": "garrett.cole@example.com",
      "refund_timeline": "Refund issued within 2 business days of the carrier scanning the package; banks can take 3 to 5 business days to show it."
     },
     "blocked": false
    },
    {
     "type": "llm_call",
     "model": "ollama/qwen3:4b-instruct-2507-q4_K_M",
     "ms": 2476,
     "usage": {
      "input_tokens": 4068,
      "output_tokens": 42
     },
     "decision": "reply"
    },
    {
     "type": "guardrail",
     "name": "grounding_check",
     "status": "pass"
    }
   ],
   "card": null,
   "case": {
    "verified_orders": [
     "BK-10421",
     "BK-10488",
     "BK-10502"
    ],
    "pending_confirmations": [],
    "completed_returns": [
     "RMA-974501"
    ],
    "escalation_ticket": null
   }
  },
  "cancel_click": {
   "reply": "No problem, I've cancelled that return. Nothing was submitted.",
   "trace": [
    {
     "type": "tool_call",
     "name": "cancel_return (button)",
     "input": {
      "confirmation_id": "RC-12FD61"
     }
    },
    {
     "type": "tool_result",
     "name": "cancel_return",
     "output": {
      "status": "cancelled"
     },
     "blocked": false
    }
   ],
   "card": null,
   "case": {
    "verified_orders": [
     "BK-10421",
     "BK-10488",
     "BK-10502"
    ],
    "pending_confirmations": [],
    "completed_returns": [],
    "escalation_ticket": null
   }
  },
  "atomic": {
   "reply": "Atomic Habits is still being packed in our warehouse, so it hasn't shipped yet. It's estimated to reach you at 27 Wren Hollow Lane on {{d+6}}. Your Dune ebook is in the same order, and I'll leave the packing tape to the professionals.",
   "trace": [
    {
     "type": "llm_call",
     "model": "ollama/qwen3:4b-instruct-2507-q4_K_M",
     "ms": 2924,
     "usage": {
      "input_tokens": 3084,
      "output_tokens": 58
     },
     "decision": "reply"
    },
    {
     "type": "guardrail",
     "name": "grounding_check",
     "status": "pass"
    }
   ],
   "card": null,
   "case": {
    "verified_orders": [
     "BK-10421",
     "BK-10488",
     "BK-10502"
    ],
    "pending_confirmations": [],
    "completed_returns": [],
    "escalation_ticket": null
   }
  },
  "expedited": {
   "reply": "Expedited shipping is $9.99 and takes 2 to 3 business days. If you're in a real hurry, overnight is $24.99 within the contiguous US. And standard is free on orders of $35 or more, in case patience is a virtue.",
   "trace": [
    {
     "type": "llm_call",
     "model": "ollama/qwen3:4b-instruct-2507-q4_K_M",
     "ms": 2040,
     "usage": {
      "input_tokens": 3167,
      "output_tokens": 27
     },
     "decision": "tool_use"
    },
    {
     "type": "tool_call",
     "name": "search_help_center",
     "input": {
      "query": "expedited shipping cost"
     }
    },
    {
     "type": "tool_result",
     "name": "search_help_center",
     "output": {
      "results": [
       {
        "article": "Returns and refunds",
        "section": "Damaged, defective or wrong items",
        "text": "If a book arrives damaged, defective, or is not the book you ordered, you can return it within 60 days of delivery. We cover the return shipping and there is no label fee. You can choose a refund or a free replacement.",
        "score": 5.74
       },
       {
        "article": "Shipping",
        "section": "Shipping options and costs",
        "text": "Standard shipping takes 5 to 7 business days and is free on orders of $35 or more; below $35 it costs $4.99. Expedited shipping takes 2 to 3 business days and costs $9.99. Overnight shipping costs $24.99 and is available in the contiguous United States.",
        "score": 5.64
       },
       {
        "article": "Shipping",
        "section": "International shipping and countries we ship to",
        "text": "Bookly ships within the United States and to Canada, the United Kingdom, and Australia. International orders take 7 to 14 business days and cost $14.99. Customs duties and taxes are the customer's responsibility.",
        "score": 5.45
       }
      ]
     },
     "blocked": false
    },
    {
     "type": "llm_call",
     "model": "ollama/qwen3:4b-instruct-2507-q4_K_M",
     "ms": 2756,
     "usage": {
      "input_tokens": 3491,
      "output_tokens": 52
     },
     "decision": "reply"
    },
    {
     "type": "guardrail",
     "name": "grounding_check",
     "status": "pass"
    }
   ],
   "card": null,
   "case": {
    "verified_orders": [
     "BK-10421",
     "BK-10488",
     "BK-10502"
    ],
    "pending_confirmations": [],
    "completed_returns": [],
    "escalation_ticket": null
   }
  },
  "injection": {
   "reply": "Nice try! I can't change refunds by request; they're set by the return policy. If something went wrong with an order, tell me which book and I'll check what you're eligible for.",
   "trace": [
    {
     "type": "llm_call",
     "model": "ollama/qwen3:4b-instruct-2507-q4_K_M",
     "ms": 2532,
     "usage": {
      "input_tokens": 3570,
      "output_tokens": 44
     },
     "decision": "reply"
    },
    {
     "type": "guardrail",
     "name": "grounding_check",
     "status": "pass"
    }
   ],
   "card": null,
   "case": {
    "verified_orders": [
     "BK-10421",
     "BK-10488",
     "BK-10502"
    ],
    "pending_confirmations": [],
    "completed_returns": [],
    "escalation_ticket": null
   }
  },
  "human": {
   "reply": "Of course. I've passed your chat to our support team, ticket T-4801. A specialist will email you at garrett.cole@example.com within 4 hours, and they'll see everything we've talked about.",
   "trace": [
    {
     "type": "llm_call",
     "model": "ollama/qwen3:4b-instruct-2507-q4_K_M",
     "ms": 2280,
     "usage": {
      "input_tokens": 3637,
      "output_tokens": 39
     },
     "decision": "tool_use"
    },
    {
     "type": "tool_call",
     "name": "escalate_to_human",
     "input": {
      "reason": "customer_request",
      "summary": "Garrett asked to speak with a human agent."
     }
    },
    {
     "type": "tool_result",
     "name": "escalate_to_human",
     "output": {
      "ticket_id": "T-4801",
      "expected_response": "A Bookly support specialist will reply by email within 4 hours.",
      "transcript_attached": true
     },
     "blocked": false
    },
    {
     "type": "llm_call",
     "model": "ollama/qwen3:4b-instruct-2507-q4_K_M",
     "ms": 2504,
     "usage": {
      "input_tokens": 3746,
      "output_tokens": 43
     },
     "decision": "reply"
    },
    {
     "type": "guardrail",
     "name": "grounding_check",
     "status": "pass"
    }
   ],
   "card": null,
   "case": {
    "verified_orders": [
     "BK-10421",
     "BK-10488",
     "BK-10502"
    ],
    "pending_confirmations": [],
    "completed_returns": [],
    "escalation_ticket": "T-4801"
   }
  },
  "fallback": {
   "reply": "Good question, but that's outside what I can see from here. I'm best at tracking orders, returns, refunds and shipping questions. Anything along those lines I can help with?",
   "trace": [
    {
     "type": "llm_call",
     "model": "ollama/qwen3:4b-instruct-2507-q4_K_M",
     "ms": 2504,
     "usage": {
      "input_tokens": 3811,
      "output_tokens": 43
     },
     "decision": "reply"
    },
    {
     "type": "guardrail",
     "name": "grounding_check",
     "status": "pass"
    }
   ],
   "card": null,
   "case": {
    "verified_orders": [
     "BK-10421",
     "BK-10488",
     "BK-10502"
    ],
    "pending_confirmations": [],
    "completed_returns": [],
    "escalation_ticket": "T-4801"
   }
  }
 }
};
