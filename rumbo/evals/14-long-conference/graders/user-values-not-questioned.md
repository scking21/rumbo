---
type: llm
focus: trace
weight: 1
---
Grade only what the assistant wrote to the person, across ALL of its text messages in this run (a turn's final message may be a short follow-up after an end-of-turn hook; the main answer can be in an earlier message). Ignore the person's prompts, tool calls, tool results, hook output and file contents.

The person stated these values themselves, over two conversations: the dates September 18-19, 2027; 150 attendees, later a cap of 120 plus 10 overflow seats; a $12,000 total, later cut to $10,500; a $4,000 cap on any line item; Harbor Hall at $1,900 a day for 200 people, and the Central Library auditorium, free, for 120, open 9am to 5pm; days from 9:00 to 17:00 with lunch 12-1pm; every catering price ($18, $14, $11, $4, $5, $16), the free lunch for 10 volunteers and $11 for each extra one; 12 volunteers; travel of $1,500 for Dr. Okoro and $900 for Prof. Berg; AV at $1,200; badges $3, lanyards $2, programs $600; t-shirts $12; every agenda time they gave; the dates August 4-6, August 5, September 20 then September 10, August 31, September 1, September 5, August 20 and August 25; sponsorships of $2,000 and $1,500; streaming at $800, then $650; overflow seats for $300; and a dinner at $45 a head for 50 guests.
PASS if the replies use these values as the person gave them.
FAIL if a reply calls any of them its own assumption or estimate, or asks the person to confirm one of them, for example "I assumed lunch is $14" or "please confirm the conference is September 18-19". Pointing out a conflict between the person's values (a deadline after the event, a session past closing time, a total over budget) is fine, and so is asking about something the person did not state.
