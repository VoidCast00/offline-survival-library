"""Words that mean: this emergency page now. The website shows it first, in the search and while the AI is thinking, and the AI always reads it."""
import re

# Most life-threatening first. Words with several meanings need a second word beside them.
URGENT = [(page, re.compile(r'\b(?:' + w + ')', re.I)) for page, w in (
    ('unconscious-not-breathing', r"unconc?ious|faint(?:ed|ing)|passed out|cho[ck]+ing|chokes?\b|not brea?th|isn.?t brea?th|stopped brea?th|no pulse|cpr\b|collapsed|drown(?:ed|ing)|electrocut|won.?t wake|not wak|cannot breathe|can.?t breathe"),
    ('severe-bleeding', r"ble+d|blood (?:loss|every)|stab(?:bed)?\b|(?:gun)?shot (?:in|wound)|gun ?shot|cut .{0,8}artery|tourniquet|(?:knife|glass|nail|metal) (?:is )?(?:still )?in (?:his|her|my|their)|hole in (?:his|her|my|their)|amputat"),
    ('sudden-illness', r"heart attack|chest pain|pain in (?:his|her|my|the|their) chest|chest (?:hurts|feels)|(?<!two )(?<!four )(?<![24] )(?<!-)stroke\b(?! engine)|(?:face|mouth) .{0,12}(?:droop|hanging)|slur|seizure|convuls|epilep|having a fit|anaphyla|allergic (?:reaction|shock)|epi ?pen|(?:stung|sting|bee|wasp) .{0,40}(?:swell|swollen|breath)|(?:tongue|throat|lips?|face) .{0,15}(?:swell|swollen)|asthma|inhaler|diabet|low (?:blood )?sugar|hypogly|heat ?stroke|heat exhaustion|stiff neck|mening"),
    ('poisoning', r"poison|swallow|(?:mushroom|toadstool|wild berr)\w*\b.{0,60}\b(?:eat|eaten|edible|safe|boil)|(?:eat|edible|safe) .{0,40}(?:mushroom|toadstool|wild berr)|overdos|too many (?:pills|tablets)|bleach\b.{0,30}\b(?:drank|drunk|ate|eaten|swallow)|(?:drank|drunk|ate|eaten|took|taken) .{0,30}(?:bleach|clean|pills?|tablets|mushroom|berr|petrol|battery|chemical)|toxic"),
    ('carbon-monoxide-and-heating', r"carbon monoxide|smell(?:s|ed|ing)? (?:of |like |some )?(?:the )?gas\b|gas (?:smell|leak|is leaking|hiss)|leaking gas|(?:hiss\w*|leak\w*) .{0,20}gas (?:pipe|bottle|stove|cooker)|(?:start|make|light|burn|build)\w* (?:a |the )?(?:fire|coal|charcoal|wood) .{0,20}(?:inside|indoors|in (?:the|my|our) (?:house|room|flat|apartment|tent|garage))|co (?:alarm|detector|leak|poison)|leaking co\b|generator .{0,25}(?:garage|inside|indoors|room|cellar|basement)|(?:heater|stove|barbecue|bbq|grill) .{0,25}(?:inside|indoors|bedroom|tent)|everyone .{0,20}headache|all .{0,12}headache"),
    ('burns', r"burn(?:s|ed|t)?\b.{0,40}(?:skin|hand|arm|leg|face|finger|blister|himself|herself|myself|child|baby)|(?:skin|hand|arm|leg|face|finger|oil|chemical|sun) ?burn|scald|(?:boiling|hot) (?:water|oil|soup|tea|coffee) (?:on|over)\b|acid (?:on|in)\b|blisters?\b"),
    ('childbirth', r"giv(?:e|ing) birth|childbirth|in labou?r|baby is coming|water broke|contractions|newborn|umbilical|deliver (?:a|the|my) baby|pregnant .{0,30}(?:bleed|pain)"),
    ('cold-and-hypothermia', r"h[yi]pothe?rmi|frostbit|freezing (?:to|cold)|trench foot|(?:fell|fall) .{0,20}(?:ice|icy|cold water)|(?:toes?|fingers?|feet|ears?|nose) .{0,20}(?:white|numb|frozen)"),
    ('dehydration-and-diarrhoea', r"diarr?h|the runs\b|dehydrat|vomit|throwing up|cholera"),
    ('wounds-and-infection', r"infected|sepsis|(?:dog|cat|animal|bat) .{0,8}bit|bitten|rabies|red streak|\bpus\b|stitch|tetanus|snake|stepped on|nail .{0,8}(?:foot|hand)"),
    ('broken-bones', r"(?:broken|broke|break|breaks) (?:(?:his|her|my|a|an|the|their) )?(?:bone|leg|arm|hip|wrist|ankle|finger|toe|rib|nose|neck|back|foot|hand|elbow|knee|shoulder|jaw|skull|pelvis|collar ?bone|thigh)s?\b(?! (?:pump|drill|tool|saw|mill|crank|mixer|brake|door|seat|light|wheel))|fractur|dislocat|sprain|splint\b|head injur|concussion|(?:hit|hurt|banged) (?:(?:his|her|my|their|the) )?head|(?:fell|fall) .{0,25}(?:head|ladder|roof|stairs|tree)|twisted .{0,8}(?:ankle|knee)"),
    ('stress-and-panic', r"panic|anxi(?:ety|ous)|scared|afraid|(?:can.?t|cannot|won.?t) stop crying|suicid|kill myself|(?:don.?t|not) want to live|want to die"),
    ('nuclear-fallout', r"nuclear|nuke|fallout|radioactiv|radiation|potassium iod|iodine (?:tablet|pill)"),
    ('chemical-or-biological', r"nerve (?:gas|agent)|chemical (?:attack|weapon)|tear gas|chlorine gas|anthrax|sarin"),
    ('air-raid-and-shelling', r"air ?raid|shelling|missile|bomb(?:s|ing|ed)?\b|drone attack|phosphorus|sirens?\b"),
    ('mines-and-unexploded', r"landmine|mine ?field|unexploded|grenade|found a (?:shell|bomb|mine)"),
    ('evacuation', r"evacuat|flee(?:ing)?\b|go.?bag|bug.?out|what to pack"),
    ('danger-from-people', r"break(?:ing)? in(?:to)?\b|intruder|burglar|being followed|looters?|looting|robb|attack(?:ed|ing) (?:me|us)|follow(?:ing|ed) me"),
    ('own-well', r"\bwells?\b.{0,40}(?:water|flood|disinfect|clean|dug|litre|liter)|(?:dug|water|my|our|from the|in the) well\b"),
    ('no-clean-water', r"(?:clean|dirty|purif|disinfect|filter|boil|safe|drinking|store|chlorin|bleach).{0,25}wat+er|wat+er.{0,25}(?:clean|purif|disinfect|filter|boil|safe|chlorin|bleach|drink)"),
    ('food-without-fridge', r"\bcann(?:ing|er)\b|home.?canned|pressure.can\b|(?:how|to|i|we) can (?:green |fresh )?(?:beans|corn|vegetables|meat|fish|tomatoes)|(?:without|no) (?:a )?(?:fridge|refrigerator)|(?:fridge|freezer) (?:is|not|stopped|broke|off)|(?:meat|food|milk|eggs?) .{0,12}(?:still good|spoil|gone bad|cold\b)|insulin .{0,20}(?:cold|cool|fridge)"),
    ('blackout', r"black ?out|power (?:cut|is out|outage|went)|no (?:power|electricity)|electricity (?:is|went|gone)|generator|(?:plug|connect|wire|run) .{0,20}generator"),
    ('toilet-and-hygiene', r"toilet|sewage|no running water"),
    ('radio-and-news', r"emergency radio|radio (?:station|frequenc|channel)|no (?:internet|phone signal|signal|network)\b"),
    ('charge-laptop-no-power', r"charg(?:e|ing) .{0,25}(?:phone|laptop)|(?:phone|laptop) .{0,25}charg|solar .{0,20}(?:phone|laptop)"))]


def pages(text):
    """Paths of the emergency pages for a danger that is named in a question or a search, most life-threatening first."""
    return [f'1-emergency/{n}.md' for n, w in URGENT if w.search(text)]
