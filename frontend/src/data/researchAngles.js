/**
 * researchAngles.js — Research-angle taxonomy for browsable, click-to-search entry points.
 *
 * This is DATA, not logic. Each angle is a label + a natural-language query that gets
 * sent to the existing semantic search endpoint when the user clicks it.
 *
 * ── Taxonomy source (why the groups are what they are) ────────────────────────────
 * The five core groups follow the empirically-derived intellectual core of the IS
 * discipline from:
 *     Sidorova, Evangelopoulos, Valacich & Ramakrishnan (2008),
 *     "Uncovering the Intellectual Core of the Information Systems Discipline,"
 *     MIS Quarterly 32(3), 467–482.
 * That study used latent semantic analysis over ISR, MISQ, and JMIS (1985–2006) —
 * the same three journals LitScope covers — and found five stable research areas:
 * IT & Individuals, IT & Groups, IT & Organizations, IT & Markets, and IS Development.
 *
 * The sixth group, "Emerging Areas," covers contemporary topics that postdate the 2008
 * study. It follows current MIS Quarterly senior-editor subfields (e.g. AI & analytics,
 * security, behavioral IS) — see https://misq.umn.edu/misq .
 *
 * ── How to add a NEW DOMAIN (e.g. Marketing, Finance, Public Health) ──────────────
 *   Append another object to DOMAINS with a unique `id`. Its `groups` follow the same
 *   shape. Nothing else in the app needs to change — the Search page renders whatever
 *   is here, and shows a domain switcher automatically when more than one domain exists.
 *
 * Guidelines for writing a good `query`:
 *   - Describe the RESEARCH ANGLE in a full natural-language sentence (SPECTER embeds
 *     meaning, so richer phrasing beats a bare keyword).
 *   - If a canonical theory name fits the angle, include it — the backend gives a
 *     theory-match bonus (see backend/litscope/searcher.py _THEORY_ALIASES).
 */

export const DOMAINS = [
  {
    id: 'is',
    label: 'Information Systems',
    // Core groups from Sidorova et al. (2008), MISQ 32(3).
    groups: [
      {
        level: 'IT & Individuals',
        angles: [
          { label: 'Technology Adoption & Use',    query: 'Why do individuals adopt, accept, or resist new information systems and technologies?' },
          { label: 'Continued Use & Habit',         query: 'What drives continued use, habit formation, and post-adoption behavior of information systems?' },
          { label: 'Technostress & Overload',       query: 'How do technostress, information overload, and interruptions affect users at work?' },
          { label: 'Trust & Uncertainty',           query: 'How does trust affect online transactions and behavior under uncertainty?' },
          { label: 'Privacy Concerns & Disclosure', query: 'How do privacy concerns shape information disclosure behavior and the privacy calculus?' },
          { label: 'Algorithm Aversion',            query: 'When do people rely on, resist, or appreciate algorithmic advice and automated decision making?' },
          { label: 'IT Identity & Addiction',       query: 'How do users form IT identity, compulsive use, and problematic technology dependence?' },
        ],
      },
      {
        level: 'IT & Groups',
        angles: [
          { label: 'Virtual Teams & Collaboration', query: 'How do virtual teams coordinate, collaborate, and perform when working through information technology?' },
          { label: 'Online Communities & UGC',      query: 'What drives participation and user-generated content in online communities?' },
          { label: 'Social Media & Networks',       query: 'How does social media use and social network structure affect behavior and outcomes?' },
          { label: 'Open Source & Communities',     query: 'What motivates contribution and governance in open source software communities?' },
          { label: 'Crowdsourcing',                 query: 'How do organizations use crowdsourcing to mobilize distributed contributors to solve problems?' },
        ],
      },
      {
        level: 'IT & Organizations',
        angles: [
          { label: 'IT Business Value',             query: 'How does IT investment affect firm performance, productivity, and business value?' },
          { label: 'Digital Transformation',        query: 'How do firms undergo digital transformation and reinvent business models with technology?' },
          { label: 'IT Governance & Alignment',     query: 'How is IT governance managed and aligned with business strategy?' },
          { label: 'Enterprise Systems (ERP)',      query: 'What drives success and organizational change in enterprise system and ERP implementation?' },
          { label: 'Knowledge Management',          query: 'How do organizations manage knowledge sharing, creation, and reuse through information systems?' },
          { label: 'IT Workforce & Careers',        query: 'What shapes IT professionals, their careers, turnover, and human capital?' },
        ],
      },
      {
        level: 'IT & Markets',
        angles: [
          { label: 'E-commerce & Online Retail',    query: 'What influences consumer behavior, conversion, and outcomes in e-commerce and online retail?' },
          { label: 'Platform & Two-sided Markets',   query: 'How do digital platforms, network effects, and two-sided markets create and capture value?' },
          { label: 'Online Reviews & WOM',          query: 'How do online reviews, ratings, and electronic word-of-mouth influence sales and decisions?' },
          { label: 'Digital Pricing & Auctions',    query: 'How are pricing, auctions, and mechanism design used in digital markets?' },
          { label: 'Crowdfunding',                  query: 'What determines success and backer behavior in crowdfunding campaigns?' },
          { label: 'Sharing Economy',               query: 'How do sharing-economy platforms shape provider and consumer behavior?' },
        ],
      },
      {
        level: 'IS Development',
        angles: [
          { label: 'Systems Analysis & Design',     query: 'How are information systems analyzed, modeled, and designed?' },
          { label: 'Agile & Software Development',   query: 'What practices and factors shape agile software development and developer productivity?' },
          { label: 'Design Science & IT Artifacts', query: 'How are IT artifacts built and evaluated using design science research?' },
          { label: 'Requirements Engineering',      query: 'How are system requirements elicited, specified, and managed in IS projects?' },
          { label: 'IS Project Management',         query: 'What drives success, risk, and control in information systems project management?' },
        ],
      },
      {
        // Contemporary topics postdating Sidorova (2008); follows current MISQ SE areas.
        level: 'Emerging Areas',
        angles: [
          { label: 'AI & Analytics',                query: 'How do artificial intelligence, machine learning, and analytics reshape decisions and work in organizations?' },
          { label: 'Algorithmic Fairness & Ethics', query: 'How are fairness, bias, accountability, and ethics addressed in AI and algorithmic systems?' },
          { label: 'Cybersecurity',                 query: 'How do users and organizations respond to cybersecurity and information security threats and protection motivation?' },
          { label: 'Misinformation & Fake News',    query: 'How does misinformation, fake news, and rumor spread and get countered online?' },
          { label: 'Digital Divide',                query: 'How does the digital divide affect access, use, and equity of information technology?' },
        ],
      },
    ],
  },
]
