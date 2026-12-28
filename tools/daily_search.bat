@echo off
REM Morning job search, run by Windows Task Scheduler ("JobFinder daily search").
REM Finds new leads and adds them to the dashboard. It never writes resumes,
REM contacts employers or applies: Megan decides that in her next chat.
cd /d "%~dp0.."
if not exist logs mkdir logs
set LOG=logs\daily_search.log
echo ==== %date% %time% ==== >> "%LOG%"
claude -p "Run the find-jobs workflow as an unattended morning search. Today's date is in the system context. Do steps 1-4 only: launch 2-3 job-searcher agents (Ottawa-Gatineau boards; fully remote Canada; her watched employers' career pages), skipping anything already in the database, with every lead added via add_job. Do NOT write resumes, run the pipeline, send email, contact employers or apply. If preferences or profile are missing, stop. Finish with log_activity summarising how many new leads were found, which employers, and which sites could not be read." --allowedTools "Agent" "mcp__jobfinder" "WebSearch" "WebFetch" "Read" "Glob" "Grep" >> "%LOG%" 2>&1
