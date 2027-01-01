import unittest

from retrieval import retrieve


class RetrievalTests(unittest.TestCase):
    def test_cosine_not_dot_product(self):
        chunks = {"long": [100, 100], "aligned": [1, 0]}
        self.assertEqual(retrieve([1, 0], chunks, 1), ["aligned"])

    def test_evidence_at_rank_six(self):
        # 人工向量，人工指定 evidence 为唯一有答案的片段。
        chunks = {"evidence": [1, 5], **{str(i): [1, i] for i in range(5)}}
        self.assertEqual(retrieve([1, 0], chunks, 5), list("01234"))
        self.assertEqual(retrieve([1, 0], chunks, 6), [*list("01234"), "evidence"])

    def test_ties_and_limits(self):
        chunks = {"z": [0, 1], "a": [0, 2], "b": [-1, 0]}
        for k in (0, -1):
            self.assertEqual(retrieve([1, 0], chunks, k), [])
        self.assertEqual(retrieve([1, 0], chunks, 9), ["z", "a", "b"])
        self.assertEqual(retrieve([1, 0], {}, 3), [])


if __name__ == "__main__":
    unittest.main()
