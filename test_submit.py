import unittest
from unittest.mock import patch, MagicMock
import os
import datetime
import submit

class TestSubmit(unittest.TestCase):

    @patch('subprocess.run')
    def test_get_job_count(self, mock_run):
        # Mock squeue output
        mock_run.return_value = MagicMock(returncode=0, stdout="job1\njob2\njob3\n")
        count = submit.get_job_count("testuser")
        self.assertEqual(count, 3)
        mock_run.assert_called_with(['squeue', '-u', 'testuser', '-h'], capture_output=True, text=True)

        # Mock empty squeue
        mock_run.return_value = MagicMock(returncode=0, stdout="")
        count = submit.get_job_count("testuser")
        self.assertEqual(count, 0)

    @patch('subprocess.run')
    def test_submit_job(self, mock_run):
        mock_run.return_value = MagicMock(returncode=0, stdout="Submitted batch job 1234")
        success = submit.submit_job("test.sh")
        self.assertTrue(success)
        mock_run.assert_called_with(['sbatch', 'test.sh'], capture_output=True, text=True, check=True)

    @patch('os.path.exists')
    @patch('os.rename')
    @patch('subprocess.run')
    def test_check_completed_jobs(self, mock_run, mock_rename, mock_exists):
        # Mock sacct output
        mock_run.side_effect = [
            # First call: sacct
            MagicMock(returncode=0, stdout="JobID\n------------\n1234\n1235\n"),
            # Second call: scontrol show job 1234
            MagicMock(returncode=0, stdout="JobId=1234 Command=/path/to/test1_submitted.sh\n"),
            # Third call: scontrol show job 1235
            MagicMock(returncode=0, stdout="JobId=1235 Command=/path/to/test2_submitted.sh\n")
        ]
        mock_exists.return_value = True

        start_time = datetime.datetime(2023, 1, 1)
        submit.check_completed_jobs("testuser", start_time)

        # Check if rename was called correctly
        self.assertEqual(mock_rename.call_count, 2)
        mock_rename.assert_any_call("/path/to/test1_submitted.sh", "/path/to/test1_finished.sh")
        mock_rename.assert_any_call("/path/to/test2_submitted.sh", "/path/to/test2_finished.sh")

    @patch('glob.glob')
    @patch('os.rename')
    @patch('submit.submit_job')
    @patch('submit.get_job_count')
    @patch('submit.check_completed_jobs')
    def test_run_submission_cycle(self, mock_check, mock_count, mock_submit, mock_rename, mock_glob):
        args = MagicMock()
        args.user = "testuser"
        args.max_jobs = 5
        args.task_dir = "/tasks"

        start_time = datetime.datetime.now()

        # Scenario: 2 jobs running, 5 max, 3 space. 2 scripts available.
        mock_count.return_value = 2
        mock_glob.return_value = ["/tasks/s1.sh", "/tasks/s2.sh", "/tasks/s3_submitted.sh"]
        mock_submit.return_value = True

        submit.run_submission_cycle(args, start_time)

        mock_check.assert_called_once_with("testuser", start_time)
        mock_submit.assert_any_call("/tasks/s1.sh")
        mock_submit.assert_any_call("/tasks/s2.sh")
        self.assertEqual(mock_submit.call_count, 2)
        self.assertEqual(mock_rename.call_count, 2)

if __name__ == '__main__':
    unittest.main()
