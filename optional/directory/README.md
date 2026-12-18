# Where to look

Start with the file that fits your search. Each CSV opens in a spreadsheet. Filter on `mode` to separate sources the collector can read from places to check yourself.

| File | Entries | What you’ll find |
| --- | ---: | --- |
| [Employers](employers.csv) | 542 | Career pages, hiring portals, employer guides and examples of earlier openings |
| [Boards](boards.csv) | 137 | General and specialist job boards, communities and aggregators |
| [Directories](directories.csv) | 27 | Places to discover more employers and compare their policies |
| [Gigs](gigs.csv) | 15 | Freelance platforms, creative networks and consultancy opportunities |

Some sources serve more than one purpose. For example, ReliefWeb appears under boards and Modern Tribe’s freelance interest form appears under employers. Search the notes across the directory to find these as well.

## Search and export

Open [the live directory](https://xoarjun.github.io/next-up/) or [Open.html](../../Open.html). Try [video editor](https://xoarjun.github.io/next-up/#find=video+editor) or [marketing lead](https://xoarjun.github.io/next-up/#find=marketing+lead). Search includes suggested roles in the notes. They describe what to look for on a site. Check the site to see what is open today.

Choose **Hide leads & paused** to omit unverified leads and paused sources before exporting. **Public feeds** selects only sources the optional tracker can check. All 15 dedicated freelance sources require individual review. The tracker can still find contracts through employer feeds and job boards.

Choose **Copy view link** after filtering to share the same search on the public website, even from Open.html. The link includes the search words and filters, so leave private information out. The CSV download includes every matching row, including rows beyond the ones shown.

## Use a feed reader

Choose **RSS feeds** under source status. Copy a feed address from **Notes & sources** or import the `RSS_URL` column of [links.csv](../../links.csv). Ten sources use RSS or Atom in this edition. The other automatic checks use APIs or career pages. An empty cell means there is no configured RSS route for that source.

For technical details, match the `route` field in [the catalog](catalog.json) to the `id` in [the collector routes](../collector/routes.json). Check the provider’s terms and refresh limits before using any endpoint.

## How to read the labels

- **Auto** means this edition includes a collector route. A window covers a recent slice. An inventory aims to cover the source’s published list. Partial means a previous check was incomplete. Always consult the latest run for actual results.
- **Manual** means you can follow the link yourself. The notes flag access limits and paid features where known.
- **Account** means a login, membership or subscription may be needed for full access. Use your own account only where you choose.
- **Paused** means collection is disabled. Check the notes for an inactive board, a feed problem or an access restriction.
- **Review** marks a research lead. Verify the domain and current employer before sharing information. Links may point to a company homepage, an old job notice or a public profile.

The 110 automatic routes cover 92 employers and 18 boards. Other links are for individual browsing. A public link alone gives no permission to automate access or redistribute listings.

## Pay and working hours

Use the evidence links before drawing conclusions about a job. **Global** indicates that the employer has described a shared pay benchmark or location-independent bands across countries. **Regional** indicates that location affects pay. **Role** refers to one opening or one kind of assignment. **Unknown** includes missing evidence and claims that need confirmation. A global pay policy can coexist with a limited list of hiring countries.

An employer marked **async** describes an established asynchronous way of working. **Flexible** describes some freedom over hours. **Role** identifies a particular team or opening. Use **Async mentions** in the directory to include individual roles and boards describing async work. Ask about required overlap, shifts and travel for the actual role.

## Sources and dates

This edition combines public research from 7–18 December 2026. The starting set covered 72 boards, 65 employers and 23 directories. Further research covered remote employers, compensation policies, freelance platforms and consultancy rosters. The [Awesome Remote Job community index](https://github.com/lukasz-madon/awesome-remote-job) supplied 321 additional references before merging overlaps. Some public job or company links have been shortened to the organization’s hiring portal.

The checked date refers to the underlying research or an update to one of its findings. Blank dates indicate no individual review date. Links, policies and vacancies can change. Verify the current page before relying on a past example. On 18 December, 56 additional employer feeds returned listings through public Ashby, Greenhouse or Lever interfaces. A successful feed check confirms that the route returned openings that day. It does not verify every posting, hiring country, pay policy or working arrangement. Other references come from saved research and may have changed.

[The JSON catalog](catalog.json) contains the same 721 records as the four CSV files. The route field matches the collector identifier only for automatic sources. The other links provide public source, terms, pay or working-practice references where available.
