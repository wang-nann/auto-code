#!/usr/bin/env python3
import os
import time
import subprocess
import glob
import argparse
import datetime
import getpass

def get_job_count(user):
    """Returns the number of jobs currently in the Slurm queue for the specified user."""
    try:
        result = subprocess.run(['squeue', '-u', user, '-h'], capture_output=True, text=True)
        if result.returncode == 0:
            lines = result.stdout.strip().split('\n')
            return len([l for l in lines if l.strip()])
        return 0
    except FileNotFoundError:
        # squeue not found, likely not on a Slurm cluster
        return 0

def submit_job(script_path):
    """Submits a job using sbatch and returns True if successful."""
    try:
        result = subprocess.run(['sbatch', script_path], capture_output=True, text=True, check=True)
        print(f"Submitted {script_path}: {result.stdout.strip()}")
        return True
    except (subprocess.CalledProcessError, FileNotFoundError) as e:
        print(f"Failed to submit {script_path}: {e}")
        return False

def check_completed_jobs(user, start_time):
    """Checks for completed jobs and renames their scripts to _finished.sh."""
    try:
        # Format start_time for sacct
        start_time_str = start_time.strftime("%Y-%m-%dT%H:%M:%S")
        cmd = [
            'sacct', '--user', user, '--starttime', start_time_str,
            '--endtime', 'now', '--state', 'COMPLETED', '--format', 'JobID%20'
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            return

        lines = result.stdout.strip().split('\n')
        # Skip header and separator lines
        job_ids = []
        for line in lines[2:]:
            job_id = line.strip()
            if job_id and '.' not in job_id: # Avoid sub-steps like .batch or .extern
                job_ids.append(job_id)

        for job_id in job_ids:
            # Get the script path for the job
            cmd_show = ['scontrol', 'show', 'job', job_id]
            res_show = subprocess.run(cmd_show, capture_output=True, text=True)
            if res_show.returncode == 0:
                for line in res_show.stdout.split('\n'):
                    if "Command=" in line:
                        script_path = line.split("Command=")[1].split()[0]
                        if script_path.endswith("_submitted.sh"):
                            finished_path = script_path.replace("_submitted.sh", "_finished.sh")
                            if os.path.exists(script_path):
                                os.rename(script_path, finished_path)
                                print(f"Job {job_id} finished. Renamed {script_path} to {finished_path}")
                            elif os.path.exists(script_path.replace("_submitted.sh", ".sh")):
                                # In case it wasn't renamed to _submitted.sh for some reason
                                orig_path = script_path.replace("_submitted.sh", ".sh")
                                os.rename(orig_path, finished_path)
                                print(f"Job {job_id} finished. Renamed {orig_path} to {finished_path}")

    except FileNotFoundError:
        # sacct or scontrol not found
        pass

def run_submission_cycle(args, start_time):
    """Performs one cycle of checking completed jobs and submitting new ones."""
    # Check for completed jobs and update their status
    check_completed_jobs(args.user, start_time)

    current_count = get_job_count(args.user)
    print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] Current job count: {current_count}")

    if current_count < args.max_jobs:
        num_to_submit = args.max_jobs - current_count
        scripts = glob.glob(os.path.join(args.task_dir, "*.sh"))
        # Filter out scripts that have already been submitted or finished
        candidate_scripts = [
            s for s in scripts
            if not s.endswith("_submitted.sh") and not s.endswith("_finished.sh")
        ]
        candidate_scripts.sort()

        if not candidate_scripts:
            print("No candidate scripts found for submission.")
        else:
            to_submit = candidate_scripts[:num_to_submit]
            print(f"Found {len(candidate_scripts)} candidate(s). Submitting {len(to_submit)}.")

            for script in to_submit:
                if submit_job(script):
                    # Mark as submitted
                    new_name = script.replace(".sh", "_submitted.sh")
                    os.rename(script, new_name)
                    print(f"Renamed {script} to {new_name}")
    else:
        print(f"Queue is full ({current_count}/{args.max_jobs}).")

def main():
    parser = argparse.ArgumentParser(description="Submit tasks in a loop to Slurm.")
    parser.add_argument("--user", type=str, default=getpass.getuser(), help="Slurm username")
    parser.add_argument("--task-dir", type=str, default="./examples", help="Directory containing task scripts")
    parser.add_argument("--max-jobs", type=int, default=199, help="Maximum number of jobs allowed in the queue")
    parser.add_argument("--interval", type=int, default=300, help="Sleep interval between checks (seconds)")

    args = parser.parse_args()

    print(f"Starting submission loop for user: {args.user}")
    print(f"Watching directory: {args.task_dir}")
    print(f"Max jobs: {args.max_jobs}")
    print(f"Interval: {args.interval}s")

    start_time = datetime.datetime.now() - datetime.timedelta(minutes=5)

    while True:
        run_submission_cycle(args, start_time)
        # Update start_time to now to avoid re-processing same jobs in next cycle
        start_time = datetime.datetime.now()
        time.sleep(args.interval)

if __name__ == "__main__":
    main()
