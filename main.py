from Controller import GitController
from View import GitView


def main():

    controller = GitController()

    view = GitView()


    try:

        repo = controller.init_repository(
            "myrepo"
        )

        view.show_init(repo)


        commit = controller.commit(
            "first commit",
            "John",
            [
                (
                    0o100644,
                    "hello.txt",
                    "abc123"
                )
            ]
        )


        view.show_commit(commit)


    except Exception as e:

        view.show_error(e)



if __name__ == "__main__":
    main()