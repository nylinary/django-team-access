# Assumptions and questions

Each entry says what the brief leaves unclear and what this project assumes. Where the answer affects the design or the
rollout, it also has a question for the product owner.

## 1. One team or several?

- **Unclear:** the goal says that a staff user's rights follow from "the teams they belong to", while story 2 says that
  a staff user "belongs to at most one team".
- **Assumption:** at most one team. Story 2 states it as a rule, so it takes priority over the wording of the goal.
- **Question:** will a staff user ever need to be in two teams at once, for example while covering for a colleague?
- **If yes:** membership becomes many-to-many, and a history record has to show more than one team.

## 2. What counts as an admin action?

- **Unclear:** story 9 says "Every admin action should be logged". In Django this can mean anything done in the admin,
  or only the bulk actions on a list page.
- **Assumption:** anything done in the admin, because the story also says "read and write". Views are logged too.
- **List pages:** opening a list is one action, so it writes one record, not one for each user shown.
- **Bulk actions:** one record per object, the same as Django's built-in bulk delete. Changing a million users writes a
  million records. Grouping them into fewer records is out of scope.
- **Not logged:** signing in and out, changing your own password, and opening an empty or a confirmation form.

## 3. Who can change groups, staff accounts and the superuser flag?

- **Unclear:** the brief does not say whether anyone except superusers has `change_group` or `change_user` today. With
  Django's standard forms these permissions are enough to add rights to your own group, to make yourself a superuser, or
  to reset a superuser's password and sign in as them.
- **Assumption:** only superusers change groups, staff accounts and superuser accounts. Other staff with `change_user`
  can still edit customers.
- **Question:** was either permission given to anyone on purpose, and what do they use it for? Under this assumption
  they lose part of it, while story 8 says that the rollout must not take access away from anyone.
- **If yes:** each such case is agreed before the rollout.

## 4. Who decides which team each person joins?

- **Unclear:** there are no teams today. The brief does not say how existing staff are split into teams or who leads
  them.
- **Assumption:** this is a business decision. The business gets a report of every staff user's current rights and
  returns an approved list of staff users with their teams and leads. The rollout cannot start without this list, and
  the list is applied in one step.
- **Question:** who prepares this list, and who approves it?

## 5. What if people in one team need different rights?

- **Unclear:** a staff user has one team (story 2) and rights come only from that team (story 5). If people who have
  different rights today are put in one team, someone either loses access or gains access they should not have.
- **Assumption:** a team gives the same rights to all its members, and there are no personal rights. A person who needs
  an extra right gets a separate team, linked to the same groups plus the extra one. They keep all their rights, but the
  lead of the original team cannot manage them, and the history shows a different team.
- **Question:** for each such person, is a separate team acceptable, or should the whole team get the extra right? If
  neither works, can story 5 be relaxed so that a superuser may grant personal rights?
- **Until answered:** the rollout waits, and everyone keeps the access they have now.

## 6. How many leads can a team have, and can a lead remove another lead?

- **Unclear:** story 3 does not say how many leads a team has. Story 4 lets a lead remove members, but does not say
  whether that includes leads. Removing a lead also removes their lead mark, and story 3 leaves that to superusers.
- **Assumption:** a team can have several leads or none. Only a superuser adds or removes a lead, so a lead cannot
  remove another lead or themselves.
- **Questions:** should every team have exactly one lead? May a lead remove another lead?

## 7. Can a lead take someone from another team?

- **Unclear:** story 4 lets a lead add members, but does not say who can be added.
- **Assumption:** only active staff users who have no team. To change teams, a person is first removed from the current
  team and then added to the new one. Between these two steps they have no team rights.
- **Question:** is this acceptable, or should a lead be able to take a person from another team directly?

## 8. Who creates staff accounts?

- **Unclear:** a lead can only add people who are already staff users. The brief does not say who creates those
  accounts.
- **Assumption:** superusers do. A lead cannot turn a customer into a staff user.
- **Question:** can another team take this over, so that superusers are not needed for every new employee?
- **Proposal, not built here:** an HR team that creates staff accounts in its own interface outside the admin. It gets a
  separate permission for this instead of Django's `add_user` and `change_user`, which would also let it edit existing
  accounts (see 3). A new account has no team and therefore no rights until a lead adds it.

## 9. What happens to the members of a deactivated team?

- **Unclear:** story 7 says that deactivating a team "removes the rights its members got through it". It does not say
  whether those people stay in the team.
- **Assumption:** they stay, but an inactive team gives no rights, and its lead cannot add or remove anyone. Only a
  superuser can. If the team is activated again, everyone who is still in it gets the rights back.
- **Question:** should members be released at once, so that other leads can add them without a superuser?

## 10. Which team do records made before the rollout show?

- **Unclear:** story 6 asks for the team "as it was at the moment of the action", but before the rollout there are no
  teams.
- **Assumption:** old records show no team. Showing the current team there would not be truthful.
- **Question:** is an empty team acceptable for old records?

## 11. Can a staff account be deleted?

- **Unclear:** the history must stay truthful, but Django deletes a user's log records together with the user.
- **Assumption:** a staff user with history cannot be deleted. The account is switched off with `is_active` instead.
- **Question:** is there a rule that requires deleting staff accounts, for example to remove personal data of former
  employees?

## 12. What does the team history of a staff user show?

- **Unclear:** story 10 asks for a "team transition history", but does not say what counts as a transition.
- **Assumption:** joining and leaving a team, with the time and the person who did it. Setting or removing the lead mark
  is not a transition and is recorded only in the admin log. Each record keeps the team name as it was at that moment
  and a link to the team, so a renamed team can still be found. The person who made the change is shown without a team:
  only superusers and the lead of that same team can make it.
- **Question:** should changes of the lead mark be visible there too?

## 13. Do the period and the output format apply to all export commands?

- **Unclear:** story 11 lists three exports, but mentions the period and the formats (JSON, CSV) only next to the last
  one.
- **Assumption:** all three commands accept a period and a format.
- **Question:** are both needed for every export, or only for the export by period?

## 14. What is "staff activity"?

- **Unclear:** story 11 asks to export staff activity. This can mean a list of actions or a summary with counts.
- **Assumption:** a list, one row per action. A summary can be built from the list, but not the other way round.
- **Question:** is a ready-made summary needed as well?

## 15. What is an "error in access"?

- **Unclear:** the brief says that errors in access must be logged in stderr, but does not define them.
- **Assumption:** two kinds of events. A refusal: someone tries to do what they have no right to do, for example a lead
  tries to manage another team. A failure: the permissions of a user could not be calculated.
- **Question:** should anything else be logged there, for example staff users who have no team?

## 16. Who can see the history, and who can export it?

- **Unclear:** the brief asks to show and to export the history, but does not say to whom.
- **Assumption:** everyone who can open a record can see its history, as in Django today. The history of a team is open
  to superusers and the lead of that team. The exports are management commands, so only people with access to the
  server can run them.
- **Question:** should the history of staff accounts be hidden from other staff users? It now also shows who viewed the
  account.

## 17. Can ordinary members see their own team?

- **Unclear:** the brief says what superusers and leads do with a team, but not whether other members can open it.
- **Assumption:** they cannot. Only superusers and the lead of the team see its page. Everyone else sees only team
  names: in the history of actions and on staff profile pages.
- **Question:** should members have a read-only view of their team, for example to know who their lead is?

## 18. How long is the history kept?

- **Unclear:** the brief asks to log reads as well as writes, but does not say how long the records are needed. With
  reads, the log grows much faster than today.
- **Assumption:** the records are kept forever.
- **Question:** is there a retention period, for example because of rules about personal data?
