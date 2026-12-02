"""Original editorial questions and review-gated whole-sign life readings."""

from astai.career_rules import Approval, digest
from astai.guide_writer import Frozen


class LifeRule(Frozen):
    domain: str
    title: str
    house: int
    body: str
    positive_case: int
    negative_case: int = 0
    reading: str
    limit: str
    introduction: str
    reflection: str

    @property
    def key(self):
        return f"life.{self.domain}.occupancy"

    @property
    def fingerprint(self):
        return digest([CONVENTION, "chart_requests(seed=505)", self.key, 1, self.model_dump()])


CONVENTION = "AstAI original life reflections v1 · D1 Whole Sign · named body occupies the named house"
APPROVALS: dict[str, Approval] = {}
RULES = (
    LifeRule(
        domain="identity",
        positive_case=19,
        title="Identity and agency",
        house=1,
        body="Sun",
        reading="One traditional reading invites a question about visible authorship: when does taking the lead feel appropriate?",
        limit="Self-description belongs to the reader; a placement cannot determine character.",
        introduction="A useful self-portrait can start with a decision small enough to remember clearly. Who set the goal, whose advice mattered, and which part would you choose again? The ascendant house gives this chapter a fixed point in the natal chart.",
        reflection="Write two accounts of that decision, one from your perspective and one as a collaborator might tell it. Circle the detail only you could supply.",
    ),
    LifeRule(
        domain="learning",
        positive_case=15,
        title="Learning and practice",
        house=5,
        body="Mercury",
        reading="A traditional study lens could invite learning through explanation and checking what a listener understood.",
        limit="The chart cannot establish attainment, aptitude, or the support available to a learner.",
        introduction="Recognition can arrive long before you can use an idea unaided. A practical way to separate the two is to leave a short gap between studying a worked example and trying a fresh one. The fifth house is the reference chosen for this learning exercise.",
        reflection="Teach a small idea without notes. Ask the listener to apply it to a new example, then change the part of your explanation that caused confusion.",
    ),
    LifeRule(
        domain="work",
        positive_case=2,
        title="Work and contribution",
        house=10,
        body="Saturn",
        reading="A traditional reading could frame responsibility as a question of what can be maintained after an initial handoff.",
        limit="Occupants alone establish neither a profession nor a promotion.",
        introduction="Consider a piece of work that continued after you handed it over. The document, habit or relationship that kept it going may tell you more about your contribution than a job title does. This chapter uses the natal tenth house; the separate career guide compares additional techniques.",
        reflection="Choose one deliverable and ask its next user what they needed from you. Compare that answer with what you spent the most effort producing.",
    ),
    LifeRule(
        domain="relationships",
        positive_case=2,
        title="Close relationships",
        house=7,
        body="Venus",
        reading="A traditional partnership lens could prompt a conversation about how two people express reciprocity.",
        limit="A single chart cannot speak for another person or establish a relationship's status.",
        introduction="Reciprocity can look different to the people in the same relationship. One person might value reliable follow-through, another a chance to be heard before a decision. The seventh-house record supplies a traditional point of reference for this conversation.",
        reflection="With someone willing to take part, each name one small act of support you appreciate and one you would like to ask for. Check that both requests leave room for a different answer.",
    ),
    LifeRule(
        domain="home",
        positive_case=3,
        title="Home and belonging",
        house=4,
        body="Moon",
        reading="A traditional domestic lens may invite attention to repeated acts that help a place feel familiar.",
        limit="This gives no evidence about property, family structure, or moves.",
        introduction="Think of a place where everyday tasks are easy to begin. Light, noise, shared space and familiar objects may each matter differently. The fourth house anchors the chart record here; your descriptions supply the meaning of home.",
        reflection="Change one small feature of a room or shared routine for a week. Note who benefits, who has to adapt, and what you would put back.",
    ),
    LifeRule(
        domain="resources",
        positive_case=33,
        title="Resources and stewardship",
        house=2,
        body="Jupiter",
        reading="A traditional resource lens could raise a question about which things are worth keeping available for others.",
        limit="The record cannot establish wealth, financial returns, or future security.",
        introduction="Resources include time, tools and access to help as well as money. An inventory is more revealing if it distinguishes what you own from what you can reliably use. The second house is the reference for this chapter.",
        reflection="List one thing you can share, one you need to protect, and one commitment that depends on someone else's time. Check the last assumption with that person.",
    ),
    LifeRule(
        domain="wellbeing",
        positive_case=10,
        title="Everyday wellbeing",
        house=6,
        body="Moon",
        reading="A traditional daily-routine lens may invite reflection on how ordinary commitments fit together.",
        limit="This chapter offers no assessment of health or medical treatment.",
        introduction="Look at the shape of an ordinary day. Transitions between commitments can occupy more attention than the activities themselves. The sixth-house entry is a chart reference; only your experience can establish whether a routine suits you.",
        reflection="Sketch yesterday's transitions. Choose one handoff that could be simpler and try leaving its materials ready the evening before.",
    ),
    LifeRule(
        domain="later_life",
        positive_case=10,
        title="Later-life interests and continuity",
        house=9,
        body="Jupiter",
        reading="A traditional learning-and-transmission lens could invite a choice about an interest to revisit or pass on.",
        limit="No placement establishes retirement plans, lifespan, or a dated life event.",
        introduction="An interest can change form across a lifetime: practising a craft, documenting it, returning to it after a gap, or learning it alongside someone else. The ninth-house record and the calendar below offer two different ways to organise reflection.",
        reflection="Choose one skill or story you would like to keep accessible. Make a small record of it now and ask a person of another generation what they would want explained.",
    ),
)
