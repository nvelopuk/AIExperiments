"""
Minimal Broadcast Bus — AI Multi-Agent Communication Pattern
Demonstrates: broadcast, self-selection, response, supersession

Run: python broadcast_bus.py
"""

import asyncio
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional
from enum import Enum


# ─────────────────────────────────────────────
# MESSAGE SCHEMA
# ─────────────────────────────────────────────

class MessageType(Enum):
    FINDING    = "finding"      # New knowledge claim
    RESPONSE   = "response"     # Agent responding to a finding
    SUPERSEDES = "supersedes"   # Corrects/replaces a prior message
    CHALLENGE  = "challenge"    # Agent disputes a finding
    ALERT      = "alert"        # Oversight raising a flag


@dataclass
class Message:
    content: str
    domain_tags: list[str]
    msg_type: MessageType       = MessageType.FINDING
    confidence: float           = 1.0
    source_agent: str           = "unknown"
    supersedes_id: Optional[str] = None      # ID of message this replaces
    msg_id: str                 = field(default_factory=lambda: str(uuid.uuid4())[:8])
    timestamp: str              = field(default_factory=lambda: datetime.now().strftime("%H:%M:%S.%f")[:-3])

    def __str__(self):
        sup = f" [SUPERSEDES:{self.supersedes_id}]" if self.supersedes_id else ""
        return (
            f"[{self.timestamp}] MSG:{self.msg_id} "
            f"FROM:{self.source_agent:<20} "
            f"TYPE:{self.msg_type.value:<10} "
            f"CONF:{self.confidence:.2f} "
            f"TAGS:{self.domain_tags}"
            f"{sup}\n"
            f"           → {self.content}"
        )


# ─────────────────────────────────────────────
# BROADCAST BUS
# ─────────────────────────────────────────────

class BroadcastBus:
    """
    The global workspace — all agents subscribe, all messages broadcast.
    In the brain analogy: the neurotransmitter diffusion space.
    In digital: as close to simultaneous as asyncio allows.
    """

    def __init__(self):
        self._subscribers: list["BaseAgent"] = []
        self._message_log: list[Message] = []
        self._superseded: set[str] = set()          # Track invalidated messages

    def subscribe(self, agent: "BaseAgent"):
        self._subscribers.append(agent)
        print(f"  BUS  ← {agent.name} subscribed "
              f"(domains: {agent.domain_signature})")

    async def broadcast(self, message: Message):
        """
        Publish message to ALL subscribers simultaneously.
        Each agent self-selects whether to act on it.
        """
        # Mark any superseded messages
        if message.supersedes_id:
            self._superseded.add(message.supersedes_id)

        self._message_log.append(message)

        print(f"\n{'━'*70}")
        print(f"  BUS  ▶ BROADCAST")
        print(f"  {message}")
        if message.supersedes_id in self._superseded:
            print(f"  BUS  ⚠ MSG:{message.supersedes_id} now marked SUPERSEDED")
        print(f"{'━'*70}")

        # Fire to all agents — genuinely concurrent in asyncio
        await asyncio.gather(*[
            agent._receive(message, self)
            for agent in self._subscribers
        ])

    def is_superseded(self, msg_id: str) -> bool:
        return msg_id in self._superseded


# ─────────────────────────────────────────────
# BASE AGENT — self-selection logic lives here
# ─────────────────────────────────────────────

class BaseAgent:
    """
    Every agent receives every broadcast.
    The domain_signature determines self-selection.
    Subclasses define what they DO when they select in.
    """

    def __init__(self, name: str, domain_signature: list[str],
                 threshold: float = 0.5):
        self.name = name
        self.domain_signature = set(domain_signature)
        self.threshold = threshold

    def _relevance_score(self, message: Message) -> float:
        """
        How relevant is this message to this agent?
        Simple intersection score — real system would use embeddings.
        """
        msg_tags = set(message.domain_tags)
        if not msg_tags:
            return 0.0
        overlap = len(self.domain_signature & msg_tags)
        return overlap / len(msg_tags)

    async def _receive(self, message: Message, bus: BroadcastBus):
        """Called for every broadcast — agent decides whether to act."""
        score = self._relevance_score(message)
        relevant = score >= self.threshold

        # Oversight agent overrides this — always processes
        if not relevant and not self._always_process():
            print(f"  {self.name:<20} ○ IGNORED  "
                  f"(relevance:{score:.2f} < threshold:{self.threshold})")
            return

        print(f"  {self.name:<20} ● SELECTED "
              f"(relevance:{score:.2f})")

        await self._process(message, bus, score)

    def _always_process(self) -> bool:
        return False

    async def _process(self, message: Message, bus: BroadcastBus,
                       relevance: float):
        """Override in subclasses."""
        pass


# ─────────────────────────────────────────────
# SPECIALIST AGENTS
# ─────────────────────────────────────────────

class SpecialistAgent(BaseAgent):
    """
    Domain specialist — processes relevant messages,
    may broadcast a response or supersession.
    """

    def __init__(self, name: str, domain_signature: list[str],
                 known_facts: dict = None):
        super().__init__(name, domain_signature, threshold=0.4)
        self.known_facts: dict[str, Message] = known_facts or {}
        # key = topic string, value = current best message on that topic

    async def _process(self, message: Message, bus: BroadcastBus,
                       relevance: float):
        await asyncio.sleep(0.05)   # Simulate processing time

        # Check if we already have knowledge on this topic
        topic_key = "_".join(sorted(message.domain_tags))
        prior = self.known_facts.get(topic_key)

        if prior and not bus.is_superseded(prior.msg_id):
            # We have prior knowledge — does this change things?
            if message.confidence > prior.confidence:
                print(f"  {self.name:<20} ↑ New evidence is stronger "
                      f"({message.confidence:.2f} > {prior.confidence:.2f})")
                # Broadcast that our prior response is now superseded
                correction = Message(
                    content=(f"Updating position on [{', '.join(message.domain_tags)}]: "
                             f"deferring to MSG:{message.msg_id} "
                             f"(higher confidence evidence)"),
                    domain_tags=message.domain_tags,
                    msg_type=MessageType.SUPERSEDES,
                    confidence=message.confidence,
                    source_agent=self.name,
                    supersedes_id=prior.msg_id
                )
                self.known_facts[topic_key] = message
                await bus.broadcast(correction)
            else:
                print(f"  {self.name:<20} ≈ Prior knowledge holds "
                      f"(existing conf:{prior.confidence:.2f} >= "
                      f"new:{message.confidence:.2f})")
        else:
            # New territory — store and acknowledge
            self.known_facts[topic_key] = message
            if message.msg_type == MessageType.FINDING:
                response = Message(
                    content=(f"Acknowledged [{', '.join(message.domain_tags)}] "
                             f"finding. Integrated into domain knowledge."),
                    domain_tags=message.domain_tags,
                    msg_type=MessageType.RESPONSE,
                    confidence=relevance * message.confidence,
                    source_agent=self.name
                )
                await bus.broadcast(response)


# ─────────────────────────────────────────────
# OVERSIGHT AGENT — always listens, never ignores
# ─────────────────────────────────────────────

class OversightAgent(BaseAgent):
    """
    The DMN / ACC equivalent.
    Observes all broadcasts. Flags anomalies.
    Issues alerts when confidence is poorly calibrated
    or supersession chains grow suspiciously long.
    """

    def __init__(self):
        super().__init__(
            name="OVERSIGHT",
            domain_signature=[],    # Empty — uses _always_process instead
            threshold=0.0
        )
        self._seen: dict[str, Message] = {}
        self._supersession_chain: dict[str, int] = {}  # topic → chain length

    def _always_process(self) -> bool:
        return True

    async def _process(self, message: Message, bus: BroadcastBus,
                       relevance: float):
        await asyncio.sleep(0.01)  # Oversight is fast — just observing
        self._seen[message.msg_id] = message

        # Track supersession chain length
        if message.supersedes_id:
            topic_key = "_".join(sorted(message.domain_tags))
            chain_len = self._supersession_chain.get(topic_key, 0) + 1
            self._supersession_chain[topic_key] = chain_len

            if chain_len >= 2:
                # Multiple supersessions on same topic — flag it
                alert = Message(
                    content=(f"⚠ ALERT: [{', '.join(message.domain_tags)}] "
                             f"has been superseded {chain_len} times. "
                             f"Knowledge instability detected. "
                             f"Consider human review."),
                    domain_tags=message.domain_tags,
                    msg_type=MessageType.ALERT,
                    confidence=1.0,
                    source_agent="OVERSIGHT"
                )
                await bus.broadcast(alert)

        # Flag overconfidence on low-evidence findings
        if (message.msg_type == MessageType.FINDING
                and message.confidence > 0.95
                and "unverified" in message.content.lower()):
            alert = Message(
                content=(f"⚠ ALERT: High confidence ({message.confidence}) "
                         f"claimed on potentially unverified finding "
                         f"MSG:{message.msg_id}. Flagging for scrutiny."),
                domain_tags=message.domain_tags,
                msg_type=MessageType.ALERT,
                confidence=1.0,
                source_agent="OVERSIGHT"
            )
            await bus.broadcast(alert)


# ─────────────────────────────────────────────
# MEMORY AGENT — tracks what's still valid
# ─────────────────────────────────────────────

class MemoryAgent(BaseAgent):
    """
    Manages the knowledge lifecycle.
    Tracks what's live, what's superseded, what's confirmed.
    The hippocampus / consolidation layer.
    """

    def __init__(self):
        super().__init__(
            name="MEMORY",
            domain_signature=[],
            threshold=0.0
        )
        self._always = True
        self._store: dict[str, dict] = {}  # msg_id → {message, status, confirmations}

    def _always_process(self) -> bool:
        return True

    async def _process(self, message: Message, bus: BroadcastBus,
                       relevance: float):
        await asyncio.sleep(0.02)

        if message.msg_type == MessageType.SUPERSEDES and message.supersedes_id:
            # Mark old message superseded in store
            if message.supersedes_id in self._store:
                self._store[message.supersedes_id]["status"] = "SUPERSEDED"
                print(f"  {'MEMORY':<20} ✕ MSG:{message.supersedes_id} "
                      f"marked SUPERSEDED in store")

        elif message.msg_type == MessageType.FINDING:
            self._store[message.msg_id] = {
                "message": message,
                "status": "LIVE",
                "confirmations": 0
            }
            print(f"  {'MEMORY':<20} + MSG:{message.msg_id} "
                  f"added to store (status: LIVE)")

        elif message.msg_type == MessageType.RESPONSE:
            # A response counts as a confirmation of the finding it discusses
            for stored_id, entry in self._store.items():
                stored_msg = entry["message"]
                if (set(stored_msg.domain_tags) & set(message.domain_tags)
                        and entry["status"] == "LIVE"):
                    entry["confirmations"] += 1
                    confs = entry["confirmations"]
                    print(f"  {'MEMORY':<20} ✓ MSG:{stored_id} "
                          f"confirmations: {confs}")
                    if confs >= 2:
                        entry["status"] = "CONSOLIDATION_CANDIDATE"
                        print(f"  {'MEMORY':<20} ★ MSG:{stored_id} "
                              f"→ CONSOLIDATION_CANDIDATE")

    def summary(self):
        print(f"\n{'═'*70}")
        print(f"  MEMORY STORE SUMMARY")
        print(f"{'═'*70}")
        if not self._store:
            print("  (empty)")
        for msg_id, entry in self._store.items():
            msg = entry["message"]
            print(f"  MSG:{msg_id} | {entry['status']:<25} | "
                  f"conf:{msg.confidence:.2f} | "
                  f"confirms:{entry['confirmations']} | "
                  f"{msg.domain_tags}")
            print(f"    → {msg.content[:70]}...")


# ─────────────────────────────────────────────
# DEMO SCENARIO
# ─────────────────────────────────────────────

async def main():
    print(f"\n{'═'*70}")
    print(f"  BROADCAST BUS — MULTI-AGENT COMMUNICATION DEMO")
    print(f"{'═'*70}")

    # Build the bus
    bus = BroadcastBus()

    # Instantiate agents
    medical  = SpecialistAgent("MEDICAL",  ["medicine","oncology","biology","pharmacology"])
    physics  = SpecialistAgent("PHYSICS",  ["physics","quantum","mechanics","thermodynamics"])
    legal    = SpecialistAgent("LEGAL",    ["law","regulation","compliance","ethics"])
    oversight = OversightAgent()
    memory   = MemoryAgent()

    print(f"\n  SUBSCRIBING AGENTS:")
    for agent in [medical, physics, legal, oversight, memory]:
        bus.subscribe(agent)

    # ── SCENARIO ──────────────────────────────────────────
    # 1. A medical finding is broadcast
    # 2. Physics and legal agents ignore it (wrong domain)
    # 3. Medical agent and memory agent process it
    # 4. A second, stronger medical finding arrives
    # 5. Medical agent supersedes its prior response
    # 6. Oversight detects supersession chain, alerts
    # ──────────────────────────────────────────────────────

    print(f"\n\n  ── SCENARIO START ──────────────────────────────────────\n")

    # Step 1: Initial medical finding
    await bus.broadcast(Message(
        content="Phase II trial: compound X reduces tumour markers by 31% (n=120)",
        domain_tags=["oncology", "pharmacology", "medicine"],
        msg_type=MessageType.FINDING,
        confidence=0.78,
        source_agent="LIVE-KNOWLEDGE-LAYER"
    ))

    await asyncio.sleep(0.2)  # Let agents process

    # Step 2: Physics finding — medical/legal agents should ignore
    await bus.broadcast(Message(
        content="New quantum tunnelling result at room temperature confirmed",
        domain_tags=["quantum", "physics", "thermodynamics"],
        msg_type=MessageType.FINDING,
        confidence=0.91,
        source_agent="LIVE-KNOWLEDGE-LAYER"
    ))

    await asyncio.sleep(0.2)

    # Step 3: Stronger medical finding arrives — triggers supersession
    await bus.broadcast(Message(
        content="Phase III meta-analysis: compound X reduces tumour markers "
                "by 23% (corrected for selection bias, n=1,840)",
        domain_tags=["oncology", "pharmacology", "medicine"],
        msg_type=MessageType.FINDING,
        confidence=0.94,
        source_agent="LIVE-KNOWLEDGE-LAYER"
    ))

    await asyncio.sleep(0.2)

    # Step 4: Another update on same topic — triggers oversight alert
    await bus.broadcast(Message(
        content="Follow-up study: compound X effect varies by genetic subtype "
                "(unverified — preprint only)",
        domain_tags=["oncology", "pharmacology", "medicine"],
        msg_type=MessageType.FINDING,
        confidence=0.97,   # Suspiciously high for unverified preprint
        source_agent="LIVE-KNOWLEDGE-LAYER"
    ))

    await asyncio.sleep(0.3)

    # Final state
    memory.summary()


if __name__ == "__main__":
    asyncio.run(main())