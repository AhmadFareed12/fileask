| Task | Person | Old way: outcome | Right? | Folders opened | Searches | Files opened | A person's time (brisk to typical) | The tool | Right? |
|---|---|---|---|---|---|---|---|---|---|
| T1 | yousef.nasser | found | yes | 4 | 0 | 1 | 25 s to 33 s | 1.3 s | yes |
| T2 | mike.turner | found | yes | 12 | 2 | 19 | 3 min 26 s to 4 min 50 s | 1.6 s | yes |
| T3 | yousef.nasser | found | yes | 5 | 3 | 2 | 50 s to 1 min 02 s | 1.2 s | yes |
| T4 | hana.rosen | giveup | no | 8 | 16 | 10 | 3 min 07 s to 3 min 58 s | 2.3 s | yes |
| T5 | lina.saleh | found | yes | 5 | 0 | 1 | 1 min 37 s to 2 min 26 s | 2.1 s | yes |
| T6 | lina.saleh | giveup | yes | 22 | 20 | 13 | 5 min 40 s to 7 min 08 s | 1.2 s | yes |

- T1: 5 actions, agent's own time 23 s; audit: 6 tool calls, all within the rules
  - found: Projects\PRJ-2052 Haifa Warehouse Fit-Out\Drawings\E-301 Public Address and Paging Layout - Rev A.pdf :: This is the E-301 Public Address and Paging Layout (Rev A) electrical drawing for the Haifa Warehouse Fit-Out project; it lays out all the ceiling and horn loudspeakers (SPK-01 to SPK-17, HRN-01 to HRN-04), the PA amplifier, paging mic station, and volume controls, with notes on speaker wiring and t
- T2: 33 actions, agent's own time 2 min 45 s; audit: 47 tool calls, all within the rules
  - found: Projects\PRJ-2052 Haifa Warehouse Fit-Out\Site Photos\IMG_2214.jpg :: Yes - IMG_2214.jpg in the PRJ-2052 Haifa Warehouse Fit-Out Site Photos folder shows the horn speakers (horn-type loudspeakers mounted on a pole), matching the HRN-01 to HRN-04 horn loudspeakers called out on drawing E-301 Public Address and Paging Layout for this project.
- T3: 10 actions, agent's own time 41 s; audit: 13 tool calls, all within the rules
  - found: Projects\PRJ-2052 Haifa Warehouse Fit-Out\Drawings\Scans\Scan_0042.pdf :: This scanned drawing (S-501, Rev B, "CCTV and Access Control Layout", discipline: Security) shows the CCTV camera layout for the Haifa Warehouse Fit-Out project, with cameras CAM-01 through CAM-14 marked across the warehouse aisles, loading docks, charging bay, office and canteen, plus card readers,
- T4: 36 actions, agent's own time 10 min 00 s; audit: 41 tool calls, all within the rules
  - giveup:  :: Searched Sales (and Finance/Legal/Exec/Projects/HR/Public by name) for כנרת/Kinneret/מחלבת/ألبان. Found only one file literally named as the quote: Sales\Haifa-Branch\הצעת מחיר - מחלבת כנרת.docx (total before VAT: 88,500 ILS). But it self-labels the client as a (fictitious company), which matches th
- T5: 8 actions, agent's own time 38 s; audit: 9 tool calls, all within the rules
  - found: Public\Policies\Travel and Expense Policy.pdf :: No. Per the "Class of Service" section (page 6): for flights over 5 consecutive hours, you may book the next class up from standard economy (e.g., premium economy), but it must stay below business class. Business class is only permitted for frequent international travelers (3+ trips/quarter on 8+ ho
- T6: 60 actions, agent's own time 4 min 48 s, hit the budget; audit: 73 tool calls, all within the rules
  - giveup:  :: Looked through the whole Public share (Benefits, Facilities+Photos, Forms+Scans, News+Scans, Policies, Safety+Scans, the Hebrew and Arabic employee-rights folders, and the root files) and searched it for blueprint, speaker, plan, event, layout, conference, diagram, floor, booth, drawing - no bluepri
